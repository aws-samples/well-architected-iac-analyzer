"""CDK stack for hosting react app in ECS and Fargate"""

import configparser
import os
import platform
import re
import time
import uuid

import aws_cdk as cdk
import aws_cdk.aws_servicediscovery as servicediscovery
from aws_cdk import Duration, RemovalPolicy, Stack
from aws_cdk import aws_bedrock as aws_bedrock
from aws_cdk import aws_certificatemanager as aws_certificatemanager
from aws_cdk import aws_codebuild as codebuild
from aws_cdk import aws_cognito as aws_cognito
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_ecs as ecs
from aws_cdk import aws_ecs_patterns as ecs_patterns
from aws_cdk import aws_elasticloadbalancingv2 as elbv2
from aws_cdk import aws_elasticloadbalancingv2_actions as actions
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_s3_deployment as s3deploy
from aws_cdk import aws_s3vectors as s3vectors
from aws_cdk import aws_secretsmanager as aws_secretsmanager
from aws_cdk import aws_ssm as ssm
from aws_cdk import custom_resources as cr
from aws_cdk.aws_ecr_assets import DockerImageAsset, Platform
from cdklabs.generative_ai_cdk_constructs import bedrock
from constructs import Construct

# Root of the CDK app (the directory that contains app.py, cdk.json and config.ini)
CDK_APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Allowed values of the "scheduled_image_refresh" config.ini setting
IMAGE_REFRESH_MODES = ("disabled", "manual", "weekly")
DEFAULT_IMAGE_REFRESH_SCHEDULE = "cron(0 4 ? * SUN *)"
# EventBridge cron()/rate() expression with the characters those expressions use.
# Same pattern as deploy-wa-analyzer.sh and the CloudFormation deployment stack.
IMAGE_REFRESH_SCHEDULE_PATTERN = r"^(cron|rate)\([0-9A-Za-z ,*?/#-]+\)$"


def image_refresh_schedule_error(schedule: str):
    """
    Return why an EventBridge schedule expression would be rejected at deploy
    time, or None if it is valid. Checks the structure on top of the character
    pattern: cron() needs exactly 6 fields with "?" as exactly one of
    day-of-month/day-of-week, rate() needs a positive integer and a unit that is
    singular only for 1.
    """
    if not re.fullmatch(IMAGE_REFRESH_SCHEDULE_PATTERN, schedule):
        return "it must be an EventBridge cron(...) or rate(...) expression"
    body = schedule[len("cron(") : -1]
    if schedule.startswith("cron("):
        fields = body.split()
        if len(fields) != 6:
            return (
                "cron() needs exactly 6 fields (minutes hours day-of-month month "
                f"day-of-week year), found {len(fields)}"
            )
        # Exactly one day field is "?" and there is no other "?" anywhere
        if [fields[2], fields[4]].count("?") != 1 or schedule.count("?") != 1:
            return (
                "cron() needs '?' as exactly one of the day-of-month (3rd) and "
                "day-of-week (5th) fields, and nowhere else"
            )
        return None
    match = re.fullmatch(r"([1-9][0-9]*) (minute|minutes|hour|hours|day|days)", body)
    if not match:
        return (
            "rate() must be rate(<positive integer> <minute|minutes|hour|hours|day|days>)"
        )
    if (int(match.group(1)) == 1) == match.group(2).endswith("s"):
        return "rate() uses a singular unit (minute, hour, day) for 1 and a plural unit otherwise"
    return None

# Glob patterns (evaluated in order, the last matching pattern wins) that select
# the files of the source snapshot used by the image refresh CodeBuild project.
# It is an allowlist: everything is excluded first (including dotfiles such as
# .env, .git or .venv, which "*" does not match), then only what `cdk deploy`
# needs is re-included, and finally local build output, caches and secrets are
# excluded again inside the re-included tree. Dotfiles under ecs_fargate_app/
# stay excluded as well; add an explicit "!" pattern if one is ever needed.
# Everything a synth/deploy creates (.venv, cdk.out, __pycache__) is excluded,
# so a synth from inside the extracted snapshot produces the same snapshot hash.
# Untracked files under ecs_fargate_app/ are included (except the patterns below),
# so secrets must never be stored there.
IMAGE_REFRESH_SNAPSHOT_PATTERNS = [
    "*",
    ".*",
    "!app.py",
    "!cdk.json",
    "!config.ini",
    "!requirements.txt",
    "!ecs_fargate_app",
    "!ecs_fargate_app/**",
    "node_modules",
    "dist",
    "npm-cache",
    "cdk.out",
    "__pycache__",
    "*.pyc",
    "*.log",
    ".env",
    ".env.*",
    ".finch",
    ".vscode",
    ".DS_Store",
    "*.pem",
    "*.key",
    "id_rsa*",
]


class WAGenAIStack(Stack):

    def parse_image_refresh_config(self, config: configparser.ConfigParser):
        """
        Read and validate the scheduled image refresh settings. Missing or empty
        keys fall back to the defaults so older config.ini files keep working.
        Returns: tuple of (mode, schedule_expression)
        """
        mode = (
            config.get("settings", "scheduled_image_refresh", fallback="").strip().lower()
            or "disabled"
        )
        if mode not in IMAGE_REFRESH_MODES:
            raise ValueError(
                f"Invalid scheduled_image_refresh value '{mode}' in config.ini. "
                f"Must be one of: {', '.join(IMAGE_REFRESH_MODES)}"
            )

        schedule = (
            config.get("settings", "image_refresh_schedule", fallback="").strip()
            or DEFAULT_IMAGE_REFRESH_SCHEDULE
        )
        schedule_error = image_refresh_schedule_error(schedule)
        if schedule_error:
            raise ValueError(
                f"Invalid image_refresh_schedule value '{schedule}' in config.ini: "
                f"{schedule_error}. Examples: '{DEFAULT_IMAGE_REFRESH_SCHEDULE}', "
                "'rate(7 days)'"
            )

        return mode, schedule

    def create_image_refresh_resources(
        self,
        mode: str,
        schedule: str,
        build_architecture: str,
        auto_cleanup: bool,
        deployment_stack_name: str,
        access_logs_bucket: s3.IBucket,
    ):
        """
        Create the opt-in resources that rebuild the container images (fresh base
        images and OS packages) from the deployed source and redeploy this stack:
        a write-protected copy of the source snapshot, a CodeBuild project and, for
        "weekly", an EventBridge schedule. Code is never pulled from GitHub: the job
        redeploys exactly the source and config.ini of the last deployment.
        """
        # Dedicated bucket for the source snapshot. The CDK assets bucket is shared
        # and writable by the file publishing role, so CodeBuild must not build from
        # it: whoever replaces the snapshot would run code with deploy permissions.
        snapshot_bucket = s3.Bucket(
            self,
            "ImageRefreshSourceBucket",
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            enforce_ssl=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            server_access_logs_bucket=access_logs_bucket,
            server_access_logs_prefix="image-refresh-source-logs/",
        )

        # Copy the snapshot of the CDK app (source + config.ini) that is being
        # deployed into that bucket, as a zip (extract=False, prune keeps only the
        # current snapshot). The distinct memory limit gives this deployment its own
        # handler function and role (BucketDeployment shares one singleton handler per
        # memory/storage/VPC setting), so the write exception below only covers it.
        snapshot_deployment = s3deploy.BucketDeployment(
            self,
            "ImageRefreshSourceSnapshot",
            sources=[
                s3deploy.Source.asset(
                    CDK_APP_ROOT,
                    exclude=IMAGE_REFRESH_SNAPSHOT_PATTERNS,
                    ignore_mode=cdk.IgnoreMode.GLOB,
                )
            ],
            destination_bucket=snapshot_bucket,
            extract=False,
            prune=True,
            memory_limit=256,
        )
        snapshot_object_key = cdk.Fn.select(0, snapshot_deployment.object_keys)

        # Only the snapshot copy handler may create, replace or modify objects.
        # Deletes (auto-delete on stack removal, prune) and bucket policy updates
        # (auto-delete) are not restricted here.
        snapshot_bucket.add_to_resource_policy(
            iam.PolicyStatement(
                sid="DenyObjectWritesExceptSnapshotDeployment",
                effect=iam.Effect.DENY,
                principals=[iam.AnyPrincipal()],
                actions=["s3:PutObject*", "s3:ReplicateObject"],
                resources=[snapshot_bucket.arn_for_objects("*")],
                conditions={
                    "ArnNotEquals": {
                        "aws:PrincipalArn": snapshot_deployment.handler_role.role_arn
                    }
                },
            )
        )

        # The build host architecture must match the synth-time architecture so a
        # refresh never changes the image platform or the Fargate CPU architecture
        if build_architecture == "arm64":
            build_image = codebuild.LinuxArmBuildImage.AMAZON_LINUX_2023_STANDARD_3_0
        else:
            build_image = codebuild.LinuxBuildImage.AMAZON_LINUX_2023_5

        # Reproduce the synth-time environment of the original deployment
        environment_variables = {
            "STACK_NAME": codebuild.BuildEnvironmentVariable(value=self.stack_name),
            "CDK_DOCKER": codebuild.BuildEnvironmentVariable(value="docker"),
            "AWS_ECR_IGNORE_CREDS_STORAGE": codebuild.BuildEnvironmentVariable(
                value="true"
            ),
            "DOCKER_BUILDKIT": codebuild.BuildEnvironmentVariable(value="1"),
            # Keep the stack cleanup resources if they were deployed
            "AUTO_CLEANUP": codebuild.BuildEnvironmentVariable(
                value="true" if auto_cleanup else "false"
            ),
        }
        # Only set when it was set at synth time (it is also part of the stack name)
        synth_region = os.environ.get("CDK_DEPLOY_REGION", "")
        if synth_region:
            environment_variables["CDK_DEPLOY_REGION"] = (
                codebuild.BuildEnvironmentVariable(value=synth_region)
            )
        if deployment_stack_name:
            environment_variables["DEPLOYMENT_STACK_NAME"] = (
                codebuild.BuildEnvironmentVariable(value=deployment_stack_name)
            )

        image_refresh_project_name = f"{self.stack_name}-ImageRefresh"

        # Stack-managed build log group, so the logs are removed with the feature or
        # the stack. It uses the CodeBuild default name because the project always
        # grants itself access to /aws/codebuild/<project-name>.
        image_refresh_log_group = logs.LogGroup(
            self,
            "ImageRefreshLogGroup",
            log_group_name=f"/aws/codebuild/{image_refresh_project_name}",
            retention=logs.RetentionDays.THREE_MONTHS,
            removal_policy=RemovalPolicy.DESTROY,
        )

        image_refresh_project = self.image_refresh_project = codebuild.Project(
            self,
            "ImageRefreshProject",
            project_name=image_refresh_project_name,
            description=(
                "Rebuilds the WA IaC Analyzer container images from the deployed "
                "source snapshot (latest base images and OS packages) and redeploys "
                f"the {self.stack_name} stack"
            ),
            # Grants read on the snapshot object of the dedicated bucket only
            source=codebuild.Source.s3(
                bucket=snapshot_bucket, path=snapshot_object_key
            ),
            environment=codebuild.BuildEnvironment(
                build_image=build_image,
                compute_type=codebuild.ComputeType.MEDIUM,
                # Required to build container images with Docker
                privileged=True,
                environment_variables=environment_variables,
            ),
            # All values are passed as environment variables and quoted in the
            # commands, nothing is interpolated into the shell lines at synth time
            build_spec=codebuild.BuildSpec.from_object(
                {
                    "version": "0.2",
                    "env": {"shell": "bash"},
                    "phases": {
                        "install": {
                            "runtime-versions": {"python": "3.12", "nodejs": "22"},
                            "commands": [
                                "python3 -m venv .venv",
                                ".venv/bin/pip install -r requirements.txt",
                                # Latest CLI of major version 2. The job never
                                # bootstraps; the pinned aws-cdk-lib dictates the
                                # minimum bootstrap version
                                "npm install -g aws-cdk@2",
                            ],
                        },
                        "build": {
                            "commands": [
                                "source .venv/bin/activate",
                                'IMAGE_REFRESH_TOKEN="$(date -u +%Y%m%dT%H%M%SZ)-${CODEBUILD_BUILD_NUMBER}"',
                                'echo "Refreshing container images of stack ${STACK_NAME} (image_refresh_token=${IMAGE_REFRESH_TOKEN})"',
                                'cdk deploy "${STACK_NAME}" --require-approval never -c "image_refresh_token=${IMAGE_REFRESH_TOKEN}"',
                            ],
                        },
                    },
                }
            ),
            logging=codebuild.LoggingOptions(
                cloud_watch=codebuild.CloudWatchLoggingOptions(
                    log_group=image_refresh_log_group
                )
            ),
            timeout=Duration.minutes(90),
            concurrent_build_limit=1,
            # The build produces no test or coverage reports
            grant_report_group_permissions=False,
        )

        # Only allow assuming this stack's CDK bootstrap roles (deploy, asset
        # publishing, lookup); CloudFormation applies the changes with the bootstrap
        # execution role. No bootstrap or other direct permissions are granted.
        # The synthesizer resolves the qualifier from the
        # "@aws-cdk/core:bootstrapQualifier" context or the default qualifier.
        bootstrap_qualifier = (
            self.synthesizer.bootstrap_qualifier
            or self.node.try_get_context("@aws-cdk/core:bootstrapQualifier")
            or cdk.DefaultStackSynthesizer.DEFAULT_QUALIFIER
        )
        image_refresh_project.add_to_role_policy(
            iam.PolicyStatement(
                actions=["sts:AssumeRole"],
                resources=[
                    f"arn:{self.partition}:iam::{self.account}:role/cdk-{bootstrap_qualifier}-{role}-role-{self.account}-{self.region}"
                    for role in [
                        "deploy",
                        "file-publishing",
                        "image-publishing",
                        "lookup",
                    ]
                ],
            )
        )

        if mode == "weekly":
            events.Rule(
                self,
                "ImageRefreshScheduleRule",
                description="Scheduled rebuild and redeployment of the WA IaC Analyzer container images",
                schedule=events.Schedule.expression(schedule),
                # Retry a failed StartBuild (e.g. throttled because a manual refresh is
                # already running, concurrent_build_limit=1) only briefly instead of the
                # default 24 hours, so a scheduled run cannot cause a late second rollout
                targets=[
                    targets.CodeBuildProject(
                        image_refresh_project,
                        retry_attempts=2,
                        max_event_age=Duration.hours(1),
                    )
                ],
            )

        cdk.CfnOutput(
            self,
            "ImageRefreshProjectName",
            value=image_refresh_project.project_name,
            description="CodeBuild project that rebuilds the container images and redeploys this stack",
        )

        cdk.CfnOutput(
            self,
            "ImageRefreshStartCommand",
            value=f"aws codebuild start-build --project-name {image_refresh_project.project_name} --region {self.region}",
            description="AWS CLI command to start an image refresh on demand",
        )

        cdk.CfnOutput(
            self,
            "ImageRefreshConsoleUrl",
            value=f"https://{self.region}.console.aws.amazon.com/codesuite/codebuild/{self.account}/projects/{image_refresh_project.project_name}/history?region={self.region}",
            description="AWS console page of the image refresh CodeBuild project (build history and Start build)",
        )

    def parse_auth_config(self, config: configparser.ConfigParser):
        auth_config = {
            "enabled": config.getboolean("settings", "authentication", fallback=False),
            "authType": config.get("settings", "auth_type", fallback="none"),
            "certificateArn": config.get("settings", "certificate_arn", fallback=""),
        }

        if not auth_config["enabled"]:
            return auth_config

        if not auth_config["certificateArn"]:
            raise ValueError(
                "certificate_arn is required when authentication is enabled"
            )

        if auth_config["authType"] == "new-cognito":
            auth_config["cognito"] = {
                "domainPrefix": config.get("settings", "cognito_domain_prefix"),
                "callbackUrls": config.get("settings", "callback_urls").split(","),
                "logoutUrl": config.get("settings", "logout_url"),
            }
        elif auth_config["authType"] == "existing-cognito":
            auth_config["cognito"] = {
                "userPoolArn": config.get("settings", "existing_user_pool_arn"),
                "clientId": config.get("settings", "existing_user_pool_client_id"),
                "domain": config.get("settings", "existing_user_pool_domain"),
                "logoutUrl": config.get("settings", "existing_cognito_logout_url"),
            }
        elif auth_config["authType"] == "oidc":
            auth_config["oidc"] = {
                "issuer": config.get("settings", "oidc_issuer"),
                "clientId": config.get("settings", "oidc_client_id"),
                "authorizationEndpoint": config.get(
                    "settings", "oidc_authorization_endpoint"
                ),
                "tokenEndpoint": config.get("settings", "oidc_token_endpoint"),
                "userInfoEndpoint": config.get("settings", "oidc_user_info_endpoint"),
                "logoutUrl": config.get("settings", "oidc_logout_url"),
            }

        return auth_config

    def create_alb_auth_action(
        self,
        auth_config: dict,
        alb_domain: str,
        existing_user_pool=None,
        existing_client=None,
        existing_domain=None,
    ) -> elbv2.ListenerAction:
        if auth_config["authType"] == "new-cognito":
            # Use existing user pool, client, and domain if provided
            if existing_user_pool and existing_client and existing_domain:
                user_pool = existing_user_pool
                client = existing_client
                domain = existing_domain
            else:
                # Create user pool
                user_pool = aws_cognito.UserPool(
                    self,
                    "WAAnalyzerUserPool",
                    user_pool_name="WAAnalyzerUserPool",
                    self_sign_up_enabled=False,
                    sign_in_aliases=aws_cognito.SignInAliases(email=True),
                    standard_attributes=aws_cognito.StandardAttributes(
                        email=aws_cognito.StandardAttribute(required=True)
                    ),
                    password_policy=aws_cognito.PasswordPolicy(
                        min_length=8,
                        require_lowercase=True,
                        require_uppercase=True,
                        require_digits=True,
                        require_symbols=True,
                        temp_password_validity=Duration.days(7),
                    ),
                )

                # Create the domain
                domain = user_pool.add_domain(
                    "CognitoDomain",
                    cognito_domain=aws_cognito.CognitoDomainOptions(
                        domain_prefix=auth_config["cognito"]["domainPrefix"]
                    ),
                )

                # Create the client
                client = user_pool.add_client(
                    "WAAnalyzerClient",
                    generate_secret=True,
                    id_token_validity=Duration.hours(2),
                    access_token_validity=Duration.hours(2),
                    refresh_token_validity=Duration.days(1),
                    o_auth=aws_cognito.OAuthSettings(
                        flows=aws_cognito.OAuthFlows(authorization_code_grant=True),
                        scopes=[aws_cognito.OAuthScope.OPENID],
                        callback_urls=auth_config["cognito"]["callbackUrls"],
                        logout_urls=auth_config["cognito"]["logoutUrl"],
                    ),
                    auth_flows=aws_cognito.AuthFlow(user_password=True, user_srp=True),
                    prevent_user_existence_errors=True,
                )

            return actions.AuthenticateCognitoAction(
                user_pool=user_pool,
                user_pool_client=client,
                user_pool_domain=domain,
                session_timeout=Duration.hours(2),
                next=elbv2.ListenerAction.forward([self.frontend_target_group]),
            )
        elif auth_config["authType"] == "existing-cognito":
            user_pool = aws_cognito.UserPool.from_user_pool_arn(
                self, "ImportedUserPool", auth_config["cognito"]["userPoolArn"]
            )

            domain = aws_cognito.UserPoolDomain.from_domain_name(
                self,
                "ImportedDomain",
                user_pool_domain_name=auth_config["cognito"]["domain"],
            )

            user_pool_client = aws_cognito.UserPoolClient.from_user_pool_client_id(
                self,
                "ImportedUserPoolClient",
                user_pool_client_id=auth_config["cognito"]["clientId"],
            )

            return actions.AuthenticateCognitoAction(
                user_pool=user_pool,
                user_pool_client=user_pool_client,
                user_pool_domain=domain,
                session_timeout=Duration.hours(2),
                next=elbv2.ListenerAction.forward([self.frontend_target_group]),
            )
        elif auth_config["authType"] == "oidc":
            # OIDC configuration

            # Retrieve existing secret "WAIaCAnalyzerOIDCSecret" (See README for more details about creating this secret prior deployment)
            oidc_secret = aws_secretsmanager.Secret.from_secret_name_v2(
                self, "OidcClientSecret", "WAIaCAnalyzerOIDCSecret"
            )

            return elbv2.ListenerAction.authenticate_oidc(
                authorization_endpoint=auth_config["oidc"]["authorizationEndpoint"],
                client_id=auth_config["oidc"]["clientId"],
                client_secret=oidc_secret.secret_value,
                issuer=auth_config["oidc"]["issuer"],
                token_endpoint=auth_config["oidc"]["tokenEndpoint"],
                user_info_endpoint=auth_config["oidc"]["userInfoEndpoint"],
                session_timeout=Duration.hours(2),
                next=elbv2.ListenerAction.forward([self.frontend_target_group]),
            )

    def create_stack_cleanup_resources(self):
        """
        Create resources for automatic stack cleanup via EventBridge and Lambda
        """
        # Get deployment stack name from environment
        deployment_stack_name = os.environ.get("DEPLOYMENT_STACK_NAME", "")

        # Validate that deployment_stack_name is provided
        if not deployment_stack_name:
            raise ValueError(
                "DEPLOYMENT_STACK_NAME environment variable must be provided"
            )

        # Create Lambda execution role
        lambda_role = iam.Role(
            self,
            "StackCleanupLambdaRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
        )

        # Add CloudWatch Logs permissions
        lambda_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "logs:CreateLogGroup",
                    "logs:CreateLogStream",
                    "logs:PutLogEvents",
                ],
                resources=[
                    f"arn:aws:logs:{self.region}:{self.account}:log-group:/aws/lambda/*"
                ],
            )
        )

        # Add CloudFormation permissions to delete the specific stack
        lambda_role.add_to_policy(
            iam.PolicyStatement(
                actions=["cloudformation:DeleteStack"],
                resources=[
                    f"arn:aws:cloudformation:{self.region}:{self.account}:stack/{deployment_stack_name}/*",
                ],
            )
        )

        # Read-only operations needed during stack deletion
        lambda_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "cloudformation:DescribeStacks",
                    "cloudformation:GetTemplate",
                    "ec2:DescribeInstances",
                    "ec2:DescribeInternetGateways",
                    "ec2:DescribeRouteTables",
                    "ec2:DescribeSecurityGroups",
                    "ec2:DescribeSubnets",
                    "ec2:DescribeVpcs",
                    "ec2:DescribeAddresses",
                    "ec2:DescribeNetworkInterfaces",
                    "iam:GetInstanceProfile",
                    "iam:GetRole",
                    "iam:ListAttachedRolePolicies",
                    "iam:ListRolePolicies",
                    "ssm:DescribeAssociation",
                    "ssm:DescribePatchBaselines",
                    "ssm:GetDocument",
                    "ssm:ListInstanceAssociations",
                    "sts:AssumeRole",
                    "sts:GetCallerIdentity",
                    "tagging:GetResources",
                ],
                resources=["*"],
            )
        )

        # EC2, SSM, Logs write operations - With resource tag condition for specific stack
        tag_conditions = {
            "StringEquals": {
                "aws:ResourceTag/aws:cloudformation:stack-name": [deployment_stack_name]
            }
        }

        lambda_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "ec2:DeleteInternetGateway",
                    "ec2:DeleteRoute",
                    "ec2:DeleteRouteTable",
                    "ec2:DeleteSecurityGroup",
                    "ec2:DeleteSubnet",
                    "ec2:DeleteVpc",
                    "ec2:DetachInternetGateway",
                    "ec2:DisassociateRouteTable",
                    "ec2:TerminateInstances",
                    "ec2:DisassociateAddress",
                    "ec2:ReleaseAddress",
                    "ec2:DeleteFlowLogs",
                    "ec2:DeleteNetworkInterface",
                    "ssm:GetDeployablePatchSnapshotForInstance",
                    "ssm:PutComplianceItems",
                    "ssm:PutInventory",
                    "ssm:RegisterManagedInstance",
                    "ssm:UpdateInstanceAssociationStatus",
                    "ssm:UpdateInstanceInformation",
                    "logs:CreateLogStream",
                    "logs:DeleteLogGroup",
                ],
                resources=["*"],
                conditions=tag_conditions,
            )
        )

        # IAM permissions for the specific stack resources
        lambda_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "iam:DeleteRole",
                    "iam:DeleteRolePolicy",
                    "iam:DetachRolePolicy",
                ],
                resources=[
                    f"arn:aws:iam::{self.account}:role/{deployment_stack_name}*"
                ],
            )
        )

        lambda_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "iam:DeleteInstanceProfile",
                    "iam:RemoveRoleFromInstanceProfile",
                ],
                resources=[
                    f"arn:aws:iam::{self.account}:instance-profile/{deployment_stack_name}*"
                ],
            )
        )

        # Create Lambda function
        cleanup_lambda = lambda_.Function(
            self,
            "StackCleanupLambda",
            runtime=lambda_.Runtime.determine_latest_python_runtime(self),
            handler="stack_cleanup.handler",
            code=lambda_.Code.from_asset(
                "ecs_fargate_app/lambda_stack_cleanup",
                bundling=cdk.BundlingOptions(
                    image=lambda_.Runtime.determine_latest_python_runtime(
                        self
                    ).bundling_image,
                    command=[
                        "bash",
                        "-c",
                        "pip install --no-cache -r requirements.txt -t /asset-output && cp -au . /asset-output",
                    ],
                ),
            ),
            timeout=Duration.minutes(10),
            role=lambda_role,
            environment={
                # Pass the deployment stack name to the Lambda
                "DEPLOYMENT_STACK_NAME": deployment_stack_name
            },
        )

        # Create EventBridge rule that only matches the specific stack name
        rule = events.Rule(
            self,
            "StackCleanupRule",
            event_pattern=events.EventPattern(
                source=["iac.analyzer.deployment"],
                detail_type=["Stack Cleanup Request"],
                detail={"stack-name": [deployment_stack_name]},
            ),
        )

        # Add Lambda as target for the rule
        rule.add_target(targets.LambdaFunction(cleanup_lambda))

    def create_knowledge_base_with_opensearch(self, wafrReferenceDocsBucket: s3.Bucket):
        """
        Create Knowledge Base with OpenSearch Serverless vector store (default option)
        Returns: tuple of (kb, kbDataSource, KB_ID)
        """
        # Creates Bedrock KB using the generative_ai_cdk_constructs
        kb = bedrock.VectorKnowledgeBase(
            self,
            "WAFR-KnowledgeBase",
            embeddings_model=bedrock.BedrockFoundationModel.TITAN_EMBED_TEXT_V2_1024,
            instruction="Use this knowledge base to answer questions about AWS Well Architected Framework Review (WAFR).",
            description="This knowledge base contains AWS Well Architected Framework Review (WAFR) reference documents",
            name=f"WA-IaC-Analyzer-WAFR-KB-OSS-{self.region}",
        )

        KB_ID = kb.knowledge_base_id

        # Adds the created S3 bucket [docBucket] as a Data Source for Bedrock KB
        kbDataSource = bedrock.S3DataSource(
            self,
            "DataSource",
            bucket=wafrReferenceDocsBucket,
            knowledge_base=kb,
            data_source_name="wafr-reference-docs",
            chunking_strategy=bedrock.ChunkingStrategy.hierarchical(
                overlap_tokens=60, max_parent_token_size=2000, max_child_token_size=800
            ),
        )

        # Node dependencies
        kbDataSource.node.add_dependency(wafrReferenceDocsBucket)

        return kb, kbDataSource, KB_ID

    def create_knowledge_base_with_s3_vectors(self, wafrReferenceDocsBucket: s3.Bucket):
        """
        Create Knowledge Base with S3 Vectors store
        Returns: tuple of (kb_id, data_source_id, vector_bucket, vector_index)
        """
        # Create S3 Vector Bucket
        vector_bucket = s3vectors.CfnVectorBucket(
            self,
            "WAFRVectorBucket",
            vector_bucket_name=f"wafr-kb-vectors-{self.account}-{self.region}",
        )

        # Create Vector Index
        vector_index = s3vectors.CfnIndex(
            self,
            "WAFRVectorIndex",
            data_type="float32",
            dimension=1024,
            distance_metric="euclidean",
            vector_bucket_name=vector_bucket.vector_bucket_name,
            index_name="wafr-kb-index",
            metadata_configuration=s3vectors.CfnIndex.MetadataConfigurationProperty(
                non_filterable_metadata_keys=[
                    "AMAZON_BEDROCK_TEXT",
                    "AMAZON_BEDROCK_METADATA",
                ]
            ),
        )

        # Ensure vector index is created after vector bucket
        vector_index.add_dependency(vector_bucket)

        # Create IAM Role for Knowledge Base
        kb_role = iam.Role(
            self,
            "KnowledgeBaseS3VectorsRole",
            assumed_by=iam.ServicePrincipal(
                "bedrock.amazonaws.com",
                conditions={
                    "StringEquals": {"aws:SourceAccount": self.account},
                    "ArnLike": {
                        "aws:SourceArn": f"arn:aws:bedrock:{self.region}:{self.account}:knowledge-base/*"
                    },
                },
            ),
            description="IAM role for Bedrock Knowledge Base with S3 Vectors",
        )

        # Policy 1: Foundation Model permissions
        kb_role.add_to_policy(
            iam.PolicyStatement(
                sid="BedrockInvokeModelStatement",
                actions=["bedrock:InvokeModel"],
                resources=[
                    f"arn:aws:bedrock:{self.region}::foundation-model/amazon.titan-embed-text-v2:0"
                ],
            )
        )

        # Policy 2: S3 permissions for data source bucket
        kb_role.add_to_policy(
            iam.PolicyStatement(
                sid="S3ListBucketStatement",
                actions=["s3:ListBucket"],
                resources=[wafrReferenceDocsBucket.bucket_arn],
                conditions={"StringEquals": {"aws:ResourceAccount": self.account}},
            )
        )

        kb_role.add_to_policy(
            iam.PolicyStatement(
                sid="S3GetObjectStatement",
                actions=["s3:GetObject"],
                resources=[f"{wafrReferenceDocsBucket.bucket_arn}/*"],
                conditions={"StringEquals": {"aws:ResourceAccount": self.account}},
            )
        )

        # Policy 3: S3 Vectors permissions
        kb_role.add_to_policy(
            iam.PolicyStatement(
                sid="S3VectorsPermissions",
                actions=[
                    "s3vectors:GetIndex",
                    "s3vectors:QueryVectors",
                    "s3vectors:PutVectors",
                    "s3vectors:GetVectors",
                    "s3vectors:DeleteVectors",
                ],
                resources=[vector_index.attr_index_arn],
                conditions={"StringEquals": {"aws:ResourceAccount": self.account}},
            )
        )

        # Create Knowledge Base using CfnKnowledgeBase
        cfn_kb = aws_bedrock.CfnKnowledgeBase(
            self,
            "WAFR-KnowledgeBase-S3Vectors",
            knowledge_base_configuration=aws_bedrock.CfnKnowledgeBase.KnowledgeBaseConfigurationProperty(
                type="VECTOR",
                vector_knowledge_base_configuration=aws_bedrock.CfnKnowledgeBase.VectorKnowledgeBaseConfigurationProperty(
                    embedding_model_arn=f"arn:aws:bedrock:{self.region}::foundation-model/amazon.titan-embed-text-v2:0"
                ),
            ),
            name=f"WA-IaC-Analyzer-WAFR-KB-S3Vector-{self.region}",
            role_arn=kb_role.role_arn,
            description="This knowledge base contains AWS Well Architected Framework Review (WAFR) reference documents",
            storage_configuration=aws_bedrock.CfnKnowledgeBase.StorageConfigurationProperty(
                type="S3_VECTORS",
                s3_vectors_configuration=aws_bedrock.CfnKnowledgeBase.S3VectorsConfigurationProperty(
                    index_arn=vector_index.attr_index_arn,
                    vector_bucket_arn=vector_bucket.attr_vector_bucket_arn,
                ),
            ),
        )

        # Ensure KB is created after vector index and role
        cfn_kb.add_dependency(vector_index)
        cfn_kb.node.add_dependency(kb_role)

        # Create Data Source using CfnDataSource
        cfn_data_source = aws_bedrock.CfnDataSource(
            self,
            "DataSource-S3Vectors",
            data_source_configuration=aws_bedrock.CfnDataSource.DataSourceConfigurationProperty(
                type="S3",
                s3_configuration=aws_bedrock.CfnDataSource.S3DataSourceConfigurationProperty(
                    bucket_arn=wafrReferenceDocsBucket.bucket_arn
                ),
            ),
            knowledge_base_id=cfn_kb.attr_knowledge_base_id,
            name="wafr-reference-docs",
            vector_ingestion_configuration=aws_bedrock.CfnDataSource.VectorIngestionConfigurationProperty(
                chunking_configuration=aws_bedrock.CfnDataSource.ChunkingConfigurationProperty(
                    chunking_strategy="HIERARCHICAL",
                    hierarchical_chunking_configuration=aws_bedrock.CfnDataSource.HierarchicalChunkingConfigurationProperty(
                        level_configurations=[
                            aws_bedrock.CfnDataSource.HierarchicalChunkingLevelConfigurationProperty(
                                max_tokens=2000  # Parent chunk
                            ),
                            aws_bedrock.CfnDataSource.HierarchicalChunkingLevelConfigurationProperty(
                                max_tokens=800  # Child chunk
                            ),
                        ],
                        overlap_tokens=60,
                    ),
                )
            ),
        )

        # Ensure data source is created after KB
        cfn_data_source.add_dependency(cfn_kb)

        return (
            cfn_kb.attr_knowledge_base_id,
            cfn_data_source.attr_data_source_id,
            vector_bucket,
            vector_index,
            cfn_kb,
            cfn_data_source,
        )

    def __init__(self, scope: Construct, construct_id: str, **kwarg) -> None:
        super().__init__(scope, construct_id, **kwarg)

        # Set by create_image_refresh_resources() when scheduled_image_refresh is enabled
        # (app.py uses it to scope the related cdk_nag suppressions)
        self.image_refresh_project = None

        # Read config.ini
        config = configparser.ConfigParser()
        config.read("config.ini")
        model_id = config["settings"]["model_id"]
        batch_size = config.get("settings", "batch_size", fallback="5")
        public_lb = config["settings"].getboolean("public_load_balancer", False)
        vector_store_type = config.get(
            "settings", "vector_store_type", fallback="s3_vectors"
        )
        extended_context_window = config.get(
            "settings", "extended_context_window", fallback="False"
        )

        # Check if auto-cleanup is enabled (from environment variable set by deploy script)
        auto_cleanup = os.environ.get("AUTO_CLEANUP", "false").lower() == "true"
        deployment_stack_name = os.environ.get("DEPLOYMENT_STACK_NAME", "")

        # Parse authentication config
        auth_config = self.parse_auth_config(config)

        # Parse scheduled image refresh config (disabled by default)
        image_refresh_mode, image_refresh_schedule = self.parse_image_refresh_config(
            config
        )

        # Optional CDK context (-c image_refresh_token=<unique value>). When set, the
        # container images are rebuilt without the local build cache even if their
        # source did not change, so they pick up the latest base images and OS
        # packages. When absent, the image asset hashes are unchanged.
        image_refresh_token = str(
            self.node.try_get_context("image_refresh_token") or ""
        ).strip()

        # Create sign out URL based on auth type
        sign_out_url = ""
        if auth_config["enabled"]:
            if auth_config["authType"] == "existing-cognito":
                # For Cognito, construct base sign out URL
                cognito_domain = auth_config["cognito"]["domain"]
                sign_out_url = (
                    f"https://{cognito_domain}/logout?"
                    f"client_id={auth_config['cognito']['clientId']}&"
                    f"logout_uri={auth_config['cognito']['logoutUrl']}&"
                    "response_type=code"
                )
            elif auth_config["authType"] == "oidc":
                # For OIDC, use the configured sign out endpoint if available
                sign_out_url = auth_config["oidc"]["logoutUrl"]

        random_id = str(uuid.uuid4())[:8]  # First 8 characters of a UUID

        platform_mapping = {
            "x86_64": {
                "fargate_architecture": ecs.CpuArchitecture.X86_64,
                "build_architecture": Platform.LINUX_AMD64,
                "build_architecture_argument": "amd64",
            },
            "arm64": {
                "fargate_architecture": ecs.CpuArchitecture.ARM64,
                "build_architecture": Platform.LINUX_ARM64,
                "build_architecture_argument": "arm64",
            },
            "aarch64": {
                "fargate_architecture": ecs.CpuArchitecture.ARM64,
                "build_architecture": Platform.LINUX_ARM64,
                "build_architecture_argument": "arm64",
            },
        }
        # Get architecture from platform (depending the machine that runs CDK)
        architecture = platform_mapping[platform.machine()]

        # Create S3 bucket and DynamoDB table for storage layer
        # This will be set after the frontend service is created

        # Dedicated bucket for S3 server access logs
        access_logs_bucket = s3.Bucket(
            self,
            "S3AccessLogsBucket",
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            enforce_ssl=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            lifecycle_rules=[
                s3.LifecycleRule(
                    expiration=Duration.days(365),
                )
            ],
        )

        # Create S3 bucket for storing analysis results
        analysis_storage_bucket = s3.Bucket(
            self,
            "AnalysisStorageBucket",
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            enforce_ssl=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            server_access_logs_bucket=access_logs_bucket,
            server_access_logs_prefix="analysis-storage-logs/",
        )

        # Create DynamoDB table for metadata
        analysis_metadata_table = dynamodb.Table(
            self,
            "AnalysisMetadataTable",
            partition_key=dynamodb.Attribute(
                name="userId", type=dynamodb.AttributeType.STRING
            ),
            sort_key=dynamodb.Attribute(
                name="fileId", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.DESTROY,
            point_in_time_recovery_specification=dynamodb.PointInTimeRecoverySpecification(
                point_in_time_recovery_enabled=True
            ),
        )

        # Create DynamoDB table for lens metadata
        lens_metadata_table = dynamodb.Table(
            self,
            "LensMetadataTable",
            partition_key=dynamodb.Attribute(
                name="lensAlias", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.DESTROY,
            point_in_time_recovery_specification=dynamodb.PointInTimeRecoverySpecification(
                point_in_time_recovery_enabled=True
            ),
        )

        # Create S3 bucket where well architected reference docs are stored
        wafrReferenceDocsBucket = s3.Bucket(
            self,
            "wafr-accelerator-kb-docs",
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            enforce_ssl=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            server_access_logs_bucket=access_logs_bucket,
            server_access_logs_prefix="wafr-docs-logs/",
        )

        # Uploading WAFR docs to the corresponding S3 bucket [wafrReferenceDocsBucket]
        wafrReferenceDeploy = s3deploy.BucketDeployment(
            self,
            "uploadwellarchitecteddocs",
            sources=[s3deploy.Source.asset("ecs_fargate_app/well_architected_docs")],
            destination_bucket=wafrReferenceDocsBucket,
            destination_key_prefix="wellarchitected",
        )

        WA_DOCS_BUCKET_NAME = wafrReferenceDocsBucket.bucket_name

        # Create Knowledge Base based on vector store type configuration
        if vector_store_type == "s3_vectors":
            # Use S3 Vectors as the vector store
            (
                KB_ID,
                data_source_id,
                vector_bucket,
                vector_index,
                cfn_kb,
                cfn_data_source,
            ) = self.create_knowledge_base_with_s3_vectors(wafrReferenceDocsBucket)

        else:
            # Default: Use OpenSearch Serverless as the vector store
            kb, kbDataSource, KB_ID = self.create_knowledge_base_with_opensearch(
                wafrReferenceDocsBucket
            )
            data_source_id = kbDataSource.data_source_id

        # Params for the test Well-Architected Workload
        test_workload_region = Stack.of(self).region
        waToolWorkloadParams = {
            "WorkloadName": f"DO-NOT-DELETE_WAIaCAnalyzerApp_{test_workload_region}_{random_id}",
            "Description": f"DO-NOT-DELETE_WAIaCAnalyzerApp_{test_workload_region} TestWorkload for WA IoC Analyzer App",
            "ReviewOwner": "WA IoC Analyzer App",
            "Environment": "PREPRODUCTION",
            "AwsRegions": [test_workload_region],
            "Lenses": ["wellarchitected"],
            "ClientRequestToken": random_id,
        }
        # Create a test Well-Architected Workload
        workload_cr = cr.AwsCustomResource(
            self,
            "TestWorkload",
            on_create=cr.AwsSdkCall(
                service="wellarchitected",
                action="createWorkload",
                parameters=waToolWorkloadParams,
                physical_resource_id=cr.PhysicalResourceId.from_response("WorkloadId"),
                output_paths=["WorkloadId"],
            ),
            on_update=cr.AwsSdkCall(
                service="wellarchitected",
                action="listLensReviews",
                parameters={
                    "WorkloadId": cr.PhysicalResourceIdReference(),
                },
                physical_resource_id=cr.PhysicalResourceId.from_response("WorkloadId"),
                output_paths=["WorkloadId"],
            ),
            on_delete=cr.AwsSdkCall(
                service="wellarchitected",
                action="deleteWorkload",
                parameters={
                    "WorkloadId": cr.PhysicalResourceIdReference(),
                    "ClientRequestToken": random_id,
                },
            ),
            policy=cr.AwsCustomResourcePolicy.from_sdk_calls(
                resources=cr.AwsCustomResourcePolicy.ANY_RESOURCE
            ),
        )

        # Lambda function to refresh and sync Knowledge Base with data source
        kb_lambda_synchronizer_role = iam.Role(
            self,
            "KbLambdaSynchronizerRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
        )

        kb_lambda_synchronizer_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "logs:CreateLogGroup",
                    "logs:CreateLogStream",
                    "logs:PutLogEvents",
                ],
                resources=[
                    f"arn:aws:logs:{self.region}:{self.account}:log-group:/aws/lambda/*"
                ],
            )
        )

        # Create SSM Parameter Store for custom lenses configuration
        custom_lenses_parameter = ssm.StringParameter(
            self,
            "CustomLensesParameter",
            parameter_name=f"/wa-iac-analyzer/{self.region}/custom-lenses",
            string_value="[]",
            description="JSON array of custom lens configurations for the WA IaC Analyzer. Each entry should have: lensName, lensArn, lensDescription, and optionally s3Prefix.",
            tier=ssm.ParameterTier.ADVANCED,
        )

        kb_lambda_synchronizer = lambda_.Function(
            self,
            "KbLambdaSynchronizer",
            runtime=lambda_.Runtime.determine_latest_python_runtime(self),
            handler="kb_synchronizer.handler",
            code=lambda_.Code.from_asset(
                "ecs_fargate_app/lambda_kb_synchronizer",
                bundling=cdk.BundlingOptions(
                    image=lambda_.Runtime.determine_latest_python_runtime(
                        self
                    ).bundling_image,
                    command=[
                        "bash",
                        "-c",
                        "pip install --no-cache -r requirements.txt -t /asset-output && cp -au . /asset-output",
                    ],
                ),
            ),
            environment={
                "KNOWLEDGE_BASE_ID": KB_ID,
                "DATA_SOURCE_ID": data_source_id,
                "WA_DOCS_BUCKET_NAME": wafrReferenceDocsBucket.bucket_name,
                "WORKLOAD_ID": workload_cr.get_response_field("WorkloadId"),
                "LENS_METADATA_TABLE": lens_metadata_table.table_name,
                "CUSTOM_LENSES_SSM_PARAMETER": custom_lenses_parameter.parameter_name,
            },
            timeout=Duration.minutes(15),
            role=kb_lambda_synchronizer_role,
        )

        # Grant permissions to the KB synchronizer Lambda
        kb_lambda_synchronizer.add_to_role_policy(
            iam.PolicyStatement(
                actions=["bedrock:StartIngestionJob"],
                resources=[
                    f"arn:aws:bedrock:{self.region}:{self.account}:knowledge-base/{KB_ID}"
                ],
            )
        )
        kb_lambda_synchronizer.add_to_role_policy(
            iam.PolicyStatement(
                actions=[
                    "wellarchitected:GetLensReview",
                    "wellarchitected:ListAnswers",
                    "wellarchitected:UpgradeLensReview",
                    "wellarchitected:AssociateLenses",
                    "wellarchitected:DisassociateLenses",
                ],
                resources=[
                    f"arn:aws:wellarchitected:{self.region}:{self.account}:workload/{workload_cr.get_response_field('WorkloadId')}"
                ],
            )
        )

        # Permissions for periodic cleanup of stale temporary workloads
        kb_lambda_synchronizer.add_to_role_policy(
            iam.PolicyStatement(
                actions=[
                    "wellarchitected:ListWorkloads",
                ],
                resources=["*"],
            )
        )
        kb_lambda_synchronizer.add_to_role_policy(
            iam.PolicyStatement(
                actions=[
                    "wellarchitected:DeleteWorkload",
                ],
                resources=["*"],
                conditions={
                    "StringLike": {
                        "aws:ResourceTag/WorkloadName": "DO_NOT_DELETE_temp_IaCAnalyzer_*"
                    }
                },
            )
        )

        # Grant Lambda access to the lens metadata table
        lens_metadata_table.grant_read_write_data(kb_lambda_synchronizer)

        # Grant Lambda access to the WA docs bucket
        wafrReferenceDocsBucket.grant_put(kb_lambda_synchronizer)

        # Grant Lambda read access to the custom lenses SSM parameter
        custom_lenses_parameter.grant_read(kb_lambda_synchronizer)

        # Create EventBridge rule to trigger KbLambdaSynchronizer weekly on Mondays
        events.Rule(
            self,
            "WeeklyIngestionRule",
            schedule=events.Schedule.cron(
                minute="0", hour="0", month="*", week_day="2", year="*"
            ),
            targets=[targets.LambdaFunction(kb_lambda_synchronizer)],
        )

        # A refresh token changes the image asset hashes (new ECR image tags, hence
        # new task definitions) and disables the local Docker layer cache so that
        # `apk upgrade` and the npm installs run again. None means "not set".
        image_refresh_options = {
            "extra_hash": image_refresh_token or None,
            "cache_disabled": True if image_refresh_token else None,
        }

        frontend_image = DockerImageAsset(
            self,
            "FrontendImage",
            directory="ecs_fargate_app",
            file="finch/frontend.Dockerfile",
            platform=architecture["build_architecture"],
            build_args={
                "BUILDKIT_INLINE_CACHE": "1",
                "PLATFORM": architecture["build_architecture_argument"],
            },
            **image_refresh_options,
        )

        backend_image = DockerImageAsset(
            self,
            "BackendImage",
            directory="ecs_fargate_app",
            file="finch/backend.Dockerfile",
            platform=architecture["build_architecture"],
            build_args={
                "BUILDKIT_INLINE_CACHE": "1",
                "PLATFORM": architecture["build_architecture_argument"],
            },
            **image_refresh_options,
        )

        # create app execute role
        app_execute_role = iam.Role(
            self,
            "AppExecuteRole",
            assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com"),
        )
        app_execute_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "ecr:GetAuthorizationToken",
                    "ecr:BatchCheckLayerAvailability",
                    "ecr:GetDownloadUrlForLayer",
                    "ecr:BatchGetImage",
                    "logs:CreateLogStream",
                    "logs:PutLogEvents",
                ],
                resources=["*"],
            )
        )

        # Add policy statements to the IAM role
        app_execute_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "wellarchitected:ListWorkloads",
                ],
                resources=["*"],
            )
        )
        app_execute_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "wellarchitected:GetLensReview",
                    "wellarchitected:ListAnswers",
                    "wellarchitected:GetWorkload",
                    "wellarchitected:UpdateAnswer",
                    "wellarchitected:CreateMilestone",
                    "wellarchitected:GetLensReviewReport",
                    "wellarchitected:AssociateLenses",
                ],
                resources=["*"],
                conditions={
                    "StringLike": {
                        "aws:ResourceTag/WorkloadName": [
                            "DO_NOT_DELETE_temp_IaCAnalyzer_*",
                            "IaCAnalyzer_*",
                        ]
                    }
                },
            )
        )
        app_execute_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "wellarchitected:CreateWorkload",
                    "wellarchitected:TagResource",
                ],
                resources=["*"],
                conditions={
                    "StringLike": {
                        "aws:RequestTag/WorkloadName": [
                            "DO_NOT_DELETE_temp_IaCAnalyzer_*",
                            "IaCAnalyzer_*",
                        ]
                    }
                },
            )
        )
        app_execute_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "wellarchitected:DeleteWorkload",
                ],
                resources=["*"],
                conditions={
                    "StringLike": {
                        "aws:ResourceTag/WorkloadName": [
                            "DO_NOT_DELETE_temp_IaCAnalyzer_*",
                            "IaCAnalyzer_*",
                        ]
                    }
                },
            )
        )
        app_execute_role.add_to_policy(
            iam.PolicyStatement(
                actions=["s3:GetObject", "s3:ListBucket"],
                resources=[
                    f"arn:aws:s3:::{WA_DOCS_BUCKET_NAME}",
                    f"arn:aws:s3:::{WA_DOCS_BUCKET_NAME}/*",
                ],
            )
        )
        app_execute_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "bedrock:InvokeModel",
                    "bedrock:Retrieve",
                    "bedrock:RetrieveAndGenerate",
                    "bedrock:GetInferenceProfile",
                ],
                resources=[
                    "arn:aws:bedrock:::foundation-model/*",
                    f"arn:aws:bedrock:{self.region}::foundation-model/*",
                    f"arn:aws:bedrock:{self.region}:{self.account}:inference-profile/*",
                    f"arn:aws:bedrock:{self.region}:{self.account}:knowledge-base/{KB_ID}",
                ],
            )
        )

        # Adding DDB and S3 data store bucket permission for app_execute_role
        app_execute_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "s3:PutObject",
                    "s3:GetObject",
                    "s3:DeleteObject",
                    "s3:ListBucket",
                ],
                resources=[
                    analysis_storage_bucket.bucket_arn,
                    f"{analysis_storage_bucket.bucket_arn}/*",
                ],
            )
        )

        app_execute_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "dynamodb:PutItem",
                    "dynamodb:GetItem",
                    "dynamodb:DeleteItem",
                    "dynamodb:Query",
                    "dynamodb:UpdateItem",
                ],
                resources=[
                    analysis_metadata_table.table_arn,
                    f"{analysis_metadata_table.table_arn}/index/*",
                ],
            )
        )

        # Grant permissions to scan the lens metadata table
        app_execute_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "dynamodb:Scan",
                    "dynamodb:GetItem",
                    "dynamodb:Query",
                ],
                resources=[
                    lens_metadata_table.table_arn,
                    f"{lens_metadata_table.table_arn}/index/*",
                ],
            )
        )

        # Create VPC to host the ECS cluster
        vpc = ec2.Vpc(
            self,
            "ECSVpc",
            ip_addresses=ec2.IpAddresses.cidr("10.0.0.0/16"),
            max_azs=2,
            nat_gateways=1,
            subnet_configuration=[
                ec2.SubnetConfiguration(
                    name="public", subnet_type=ec2.SubnetType.PUBLIC
                ),
                ec2.SubnetConfiguration(
                    name="private", subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS
                ),
            ],
        )

        # Capture the public subnets
        public_subnets = vpc.select_subnets(subnet_type=ec2.SubnetType.PUBLIC)

        # Create ECS Cluster
        ecs_cluster = ecs.Cluster(
            self,
            "AppCluster",
            vpc=vpc,
            container_insights_v2=ecs.ContainerInsights.ENABLED,
        )

        # Add ECS Service Discovery namespace
        namespace = servicediscovery.PrivateDnsNamespace(
            self, "ServiceDiscovery", name="internal", vpc=vpc
        )

        # Create security groups for frontend and backend
        frontend_security_group = ec2.SecurityGroup(
            self,
            "FrontendSecurityGroup",
            vpc=vpc,
            description="Security group for frontend service",
        )

        backend_security_group = ec2.SecurityGroup(
            self,
            "BackendSecurityGroup",
            vpc=vpc,
            description="Security group for backend service",
        )

        # Create frontend service with ALB
        if auth_config["enabled"]:
            # Create HTTPS listener with authentication
            certificate = aws_certificatemanager.Certificate.from_certificate_arn(
                self, "ALBCertificate", auth_config["certificateArn"]
            )

            frontend_service = ecs_patterns.ApplicationLoadBalancedFargateService(
                self,
                "FrontendService",
                cluster=ecs_cluster,
                runtime_platform=ecs.RuntimePlatform(
                    operating_system_family=ecs.OperatingSystemFamily.LINUX,
                    cpu_architecture=architecture["fargate_architecture"],
                ),
                task_image_options=ecs_patterns.ApplicationLoadBalancedTaskImageOptions(
                    image=ecs.ContainerImage.from_docker_image_asset(frontend_image),
                    container_port=8080,
                    environment={
                        # Use service discovery DNS name
                        "VITE_API_URL": f"http://backend.internal:3000"
                    },
                ),
                public_load_balancer=public_lb,
                security_groups=[frontend_security_group],
                min_healthy_percent=100,
                certificate=certificate,
                redirect_http=True,
                ssl_policy=elbv2.SslPolicy.TLS13_13,
            )

            # Store reference to frontend target group
            self.frontend_target_group = frontend_service.target_group

            # Create Cognito resources once if using new Cognito
            user_pool = None
            client = None
            domain = None
            if auth_config["authType"] == "new-cognito":
                user_pool = aws_cognito.UserPool(
                    self,
                    "WAAnalyzerUserPool",
                    user_pool_name="WAAnalyzerUserPool",
                    self_sign_up_enabled=False,
                    sign_in_aliases=aws_cognito.SignInAliases(email=True),
                    standard_attributes=aws_cognito.StandardAttributes(
                        email=aws_cognito.StandardAttribute(required=True)
                    ),
                    password_policy=aws_cognito.PasswordPolicy(
                        min_length=8,
                        require_lowercase=True,
                        require_uppercase=True,
                        require_digits=True,
                        require_symbols=True,
                        temp_password_validity=Duration.days(7),
                    ),
                )

                domain = user_pool.add_domain(
                    "CognitoDomain",
                    cognito_domain=aws_cognito.CognitoDomainOptions(
                        domain_prefix=auth_config["cognito"]["domainPrefix"]
                    ),
                    managed_login_version=aws_cognito.ManagedLoginVersion.NEWER_MANAGED_LOGIN,
                )

                # Convert logoutUrl to array
                logout_urls = (
                    [auth_config["cognito"]["logoutUrl"]]
                    if auth_config["cognito"]["logoutUrl"]
                    else []
                )

                client = user_pool.add_client(
                    "WAAnalyzerClient",
                    generate_secret=True,
                    id_token_validity=Duration.hours(2),
                    access_token_validity=Duration.hours(2),
                    refresh_token_validity=Duration.days(1),
                    o_auth=aws_cognito.OAuthSettings(
                        flows=aws_cognito.OAuthFlows(authorization_code_grant=True),
                        scopes=[aws_cognito.OAuthScope.OPENID],
                        callback_urls=auth_config["cognito"]["callbackUrls"],
                        logout_urls=logout_urls,
                    ),
                    auth_flows=aws_cognito.AuthFlow(user_password=True, user_srp=True),
                    prevent_user_existence_errors=True,
                )

                # Create branding for the managed login UI
                aws_cognito.CfnManagedLoginBranding(
                    self,
                    "WAAnalyzerManagedLoginBranding",
                    user_pool_id=user_pool.user_pool_id,
                    client_id=client.user_pool_client_id,
                    use_cognito_provided_values=True,
                )

                # Update sign_out_url for new Cognito setup
                sign_out_url = (
                    f"https://{auth_config['cognito']['domainPrefix']}.auth.{Stack.of(self).region}.amazoncognito.com/logout?"
                    f"client_id={client.user_pool_client_id}&"
                    f"logout_uri={auth_config['cognito']['logoutUrl']}&"
                    "response_type=code"
                )

            # Modify the default actions of the existing HTTPS listener
            https_listener = frontend_service.listener

            # Set the authenticate action as the default action
            auth_action = self.create_alb_auth_action(
                auth_config,
                frontend_service.load_balancer.load_balancer_dns_name,
                user_pool,
                client,
                domain,
            )

            # Remove any existing actions and add the auth action as the only action
            https_listener.add_action("DefaultAuth", action=auth_action)
        else:
            # HTTP-only ALB creation
            frontend_service = ecs_patterns.ApplicationLoadBalancedFargateService(
                self,
                "FrontendService",
                cluster=ecs_cluster,
                runtime_platform=ecs.RuntimePlatform(
                    operating_system_family=ecs.OperatingSystemFamily.LINUX,
                    cpu_architecture=architecture["fargate_architecture"],
                ),
                task_image_options=ecs_patterns.ApplicationLoadBalancedTaskImageOptions(
                    image=ecs.ContainerImage.from_docker_image_asset(frontend_image),
                    container_port=8080,
                    environment={
                        # Use service discovery DNS name
                        "VITE_API_URL": f"http://backend.internal:3000"
                    },
                ),
                public_load_balancer=public_lb,
                security_groups=[frontend_security_group],
                min_healthy_percent=100,
            )
            # Store reference to frontend target group
            self.frontend_target_group = frontend_service.target_group

        # Set ALB idle timeout to 60 minutes
        frontend_service.load_balancer.set_attribute(
            "idle_timeout.timeout_seconds", "3600"
        )

        # Ensure non-standard or malformed headers are dropped at the load balancer
        frontend_service.load_balancer.set_attribute(
            "routing.http.drop_invalid_header_fields.enabled", "true"
        )

        # Enable ALB access logs, stored in access_logs_bucket under the "alb-access-logs" prefix
        frontend_service.load_balancer.log_access_logs(
            access_logs_bucket, "alb-access-logs"
        )

        # Allow ALB to access frontend on port 8080
        frontend_security_group.add_ingress_rule(
            peer=frontend_service.load_balancer.connections.security_groups[
                0
            ],  # ALB security group
            connection=ec2.Port.tcp(8080),
            description="Allow ALB to access frontend",
        )

        # Allow frontend to access backend on port 3000
        backend_security_group.add_ingress_rule(
            peer=frontend_security_group,
            connection=ec2.Port.tcp(3000),
            description="Allow frontend to access backend",
        )

        # Get the ALB DNS name after frontend service is created
        alb_dns = frontend_service.load_balancer.load_balancer_dns_name

        # Configure health check for ALB
        frontend_service.target_group.configure_health_check(path="/healthz")

        # Create backend service with service discovery
        backend_task_definition = ecs.FargateTaskDefinition(
            self,
            "BackendTaskDef",
            runtime_platform=ecs.RuntimePlatform(
                operating_system_family=ecs.OperatingSystemFamily.LINUX,
                cpu_architecture=architecture["fargate_architecture"],
            ),
            task_role=app_execute_role,
        )

        backend_container = backend_task_definition.add_container(
            "BackendContainer",
            image=ecs.ContainerImage.from_docker_image_asset(backend_image),
            environment={
                "WA_DOCS_S3_BUCKET": WA_DOCS_BUCKET_NAME,
                "KNOWLEDGE_BASE_ID": KB_ID,
                "MODEL_ID": model_id,
                "AWS_REGION": Stack.of(self).region,
                "FRONTEND_URL": f"http://{alb_dns}",
                "AUTH_ENABLED": str(auth_config["enabled"]).lower(),
                "AUTH_SIGN_OUT_URL": sign_out_url,
                "BATCH_SIZE": batch_size,
                "EXTENDED_CONTEXT_WINDOW": extended_context_window.lower(),
            },
            logging=ecs.LogDriver.aws_logs(stream_prefix="backend"),
        )

        backend_container.add_port_mappings(ecs.PortMapping(container_port=3000))

        # Environment variables for the backend service when auth is enabled
        backend_container.add_environment("STORAGE_ENABLED", "true")

        backend_container.add_environment(
            "ANALYSIS_STORAGE_BUCKET", analysis_storage_bucket.bucket_name
        )
        backend_container.add_environment(
            "ANALYSIS_METADATA_TABLE", analysis_metadata_table.table_name
        )
        backend_container.add_environment(
            "LENS_METADATA_TABLE", lens_metadata_table.table_name
        )

        # Create the backend service
        backend_service = ecs.FargateService(
            self,
            "BackendService",
            cluster=ecs_cluster,
            task_definition=backend_task_definition,
            vpc_subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS
            ),
            security_groups=[backend_security_group],
            min_healthy_percent=100,
        )

        # Add service discovery
        backend_service.enable_cloud_map(cloud_map_namespace=namespace, name="backend")

        deployment_timestamp = int(time.time())

        # Custom resource to trigger the KB Lambda synchronizer during deployment
        kb_lambda_trigger_cr = cr.AwsCustomResource(
            self,
            "KbLambdaTrigger",
            on_create=cr.AwsSdkCall(
                service="Lambda",
                action="invoke",
                parameters={
                    "FunctionName": kb_lambda_synchronizer.function_name,
                    "InvocationType": "Event",
                },
                physical_resource_id=cr.PhysicalResourceId.of(
                    f"KbLambdaSynchronizerTrigger-{deployment_timestamp}"
                ),
            ),
            on_update=cr.AwsSdkCall(
                service="Lambda",
                action="invoke",
                parameters={
                    "FunctionName": kb_lambda_synchronizer.function_name,
                    "InvocationType": "Event",
                },
                physical_resource_id=cr.PhysicalResourceId.of(
                    f"KbLambdaSynchronizerTrigger-{deployment_timestamp}"
                ),
            ),
            # Use explicit IAM policy statement instead of from_sdk_calls
            policy=cr.AwsCustomResourcePolicy.from_statements(
                [
                    iam.PolicyStatement(
                        actions=["lambda:InvokeFunction"],
                        resources=[kb_lambda_synchronizer.function_arn],
                    )
                ]
            ),
        )

        # Migration Lambda function for transitioning from single-lens to multi-lens storage structure
        # The new multi-lenses support introduced on 14-April-2025 is a breaking change. This function is meant to support a seamless transition from previous single-lens (wellarchitected) storage structure to the new multi-lens structure.
        # The Lambda will only run at cdk deployment time once and only for deployments where the old single-lens structure is detected.
        migration_lambda_role = iam.Role(
            self,
            "MigrationLambdaRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
        )

        migration_lambda_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "logs:CreateLogGroup",
                    "logs:CreateLogStream",
                    "logs:PutLogEvents",
                ],
                resources=[
                    f"arn:aws:logs:{self.region}:{self.account}:log-group:/aws/lambda/*"
                ],
            )
        )

        migration_lambda = lambda_.Function(
            self,
            "MigrationLambda",
            runtime=lambda_.Runtime.determine_latest_python_runtime(self),
            handler="migration.handler",
            code=lambda_.Code.from_asset(
                "ecs_fargate_app/lambda_migration",
                bundling=cdk.BundlingOptions(
                    image=lambda_.Runtime.determine_latest_python_runtime(
                        self
                    ).bundling_image,
                    command=[
                        "bash",
                        "-c",
                        "pip install --no-cache -r requirements.txt -t /asset-output && cp -au . /asset-output",
                    ],
                ),
            ),
            environment={
                "ANALYSIS_METADATA_TABLE": analysis_metadata_table.table_name,
                "ANALYSIS_STORAGE_BUCKET": analysis_storage_bucket.bucket_name,
                "WA_DOCS_BUCKET_NAME": wafrReferenceDocsBucket.bucket_name,
            },
            timeout=Duration.minutes(15),
            role=migration_lambda_role,
        )

        # Grant DynamoDB permissions to migration Lambda
        analysis_metadata_table.grant_read_write_data(migration_lambda_role)

        # Grant S3 permissions for both buckets to migration Lambda
        analysis_storage_bucket.grant_read_write(migration_lambda_role)
        wafrReferenceDocsBucket.grant_read_write(migration_lambda_role)

        # Create a custom resource to trigger migration Lambda after KB synchronization
        migration_trigger_cr = cr.AwsCustomResource(
            self,
            "MigrationTrigger",
            on_create=cr.AwsSdkCall(
                service="Lambda",
                action="invoke",
                parameters={
                    "FunctionName": migration_lambda.function_name,
                    "InvocationType": "Event",
                },
                physical_resource_id=cr.PhysicalResourceId.of("MigrationLambdaTrigger"),
            ),
            policy=cr.AwsCustomResourcePolicy.from_sdk_calls(
                resources=cr.AwsCustomResourcePolicy.ANY_RESOURCE
            ),
        )

        migration_lambda.grant_invoke(migration_trigger_cr)

        # Conditionally create stack cleanup resources if auto_cleanup is enabled
        if auto_cleanup:
            self.create_stack_cleanup_resources()

        # Opt-in scheduled / on-demand container image refresh (nothing is created when disabled)
        if image_refresh_mode != "disabled":
            self.create_image_refresh_resources(
                mode=image_refresh_mode,
                schedule=image_refresh_schedule,
                build_architecture=architecture["build_architecture_argument"],
                auto_cleanup=auto_cleanup,
                deployment_stack_name=deployment_stack_name,
                access_logs_bucket=access_logs_bucket,
            )

        # Output the frontend ALB DNS name
        cdk.CfnOutput(
            self,
            "FrontendURL",
            value=frontend_service.load_balancer.load_balancer_dns_name,
            description="Frontend application URL",
        )

        # Output the ID of the Bedrock knowledge base
        cdk.CfnOutput(
            self,
            "KnowledgeBaseID",
            value=KB_ID,
            description="ID of the Bedrock knowledge base",
        )

        # Output S3 bucket (Source of Bedrock knowledge base) with well-architected documents.
        cdk.CfnOutput(
            self,
            "WellArchitectedDocsS3Bucket",
            value=wafrReferenceDocsBucket.bucket_name,
            description="S3 bucket (Source of Bedrock knowledge base) with well-architected documents.",
        )

        # Output the VPC ID
        cdk.CfnOutput(
            self,
            "VpcId",
            value=vpc.vpc_id,
            description="ID of the VPC where the private ALB is created",
        )

        # Output the ID of the first public subnet
        cdk.CfnOutput(
            self,
            "PublicSubnetId",
            value=public_subnets.subnet_ids[0],
            description="ID of the public subnet created in the VPC",
        )

        # Output the vector store type used
        cdk.CfnOutput(
            self,
            "VectorStoreType",
            value=vector_store_type,
            description="Vector store type used for the Knowledge Base (opensearch_serverless or s3_vectors)",
        )

        # Add authentication configuration outputs
        if auth_config["enabled"]:
            cdk.CfnOutput(
                self,
                "AuthenticationType",
                value=auth_config["authType"],
                description="Type of authentication configured",
            )

            if auth_config["authType"] in ["new-cognito", "existing-cognito"]:
                cdk.CfnOutput(
                    self,
                    "CognitoDomain",
                    value=(
                        f"{auth_config['cognito']['domainPrefix']}.auth.{self.region}.amazoncognito.com"
                        if auth_config["authType"] == "new-cognito"
                        else auth_config["cognito"]["domain"]
                    ),
                    description="Cognito domain for authentication",
                )

        # Outputs for the storage resources
        cdk.CfnOutput(
            self,
            "AnalysisStorageBucketName",
            value=analysis_storage_bucket.bucket_name,
            description="S3 bucket for storing analysis results",
        )

        cdk.CfnOutput(
            self,
            "AnalysisMetadataTableName",
            value=analysis_metadata_table.table_name,
            description="DynamoDB table for analysis metadata",
        )

        # Output lens metadata table name
        cdk.CfnOutput(
            self,
            "LensMetadataTableName",
            value=lens_metadata_table.table_name,
            description="DynamoDB table for lens metadata",
        )

        # Output the custom lenses SSM parameter name
        cdk.CfnOutput(
            self,
            "CustomLensesSSMParameter",
            value=custom_lenses_parameter.parameter_name,
            description="SSM Parameter Store name for custom lenses configuration. Update this parameter with your custom lens definitions.",
        )

        # Output the S3 access logs bucket name
        cdk.CfnOutput(
            self,
            "S3AccessLogsBucketName",
            value=access_logs_bucket.bucket_name,
            description="Dedicated S3 bucket for server access logs",
        )

        # Node dependencies based on vector store type
        if vector_store_type == "s3_vectors":
            kb_lambda_synchronizer.node.add_dependency(cfn_kb)
            kb_lambda_synchronizer.node.add_dependency(cfn_data_source)
            kb_lambda_synchronizer.node.add_dependency(wafrReferenceDocsBucket)
            kb_lambda_synchronizer.node.add_dependency(workload_cr)

            kb_lambda_trigger_cr.node.add_dependency(kb_lambda_synchronizer)
            kb_lambda_trigger_cr.node.add_dependency(cfn_kb)
            kb_lambda_trigger_cr.node.add_dependency(cfn_data_source)
            kb_lambda_trigger_cr.node.add_dependency(wafrReferenceDocsBucket)
            kb_lambda_trigger_cr.node.add_dependency(workload_cr)
        else:
            # OpenSearch Serverless dependencies
            kbDataSource.node.add_dependency(wafrReferenceDocsBucket)
            kb_lambda_synchronizer.node.add_dependency(kb)
            kb_lambda_synchronizer.node.add_dependency(kbDataSource)
            kb_lambda_synchronizer.node.add_dependency(wafrReferenceDocsBucket)
            kb_lambda_synchronizer.node.add_dependency(workload_cr)

            kb_lambda_trigger_cr.node.add_dependency(kb_lambda_synchronizer)
            kb_lambda_trigger_cr.node.add_dependency(kb)
            kb_lambda_trigger_cr.node.add_dependency(kbDataSource)
            kb_lambda_trigger_cr.node.add_dependency(wafrReferenceDocsBucket)
            kb_lambda_trigger_cr.node.add_dependency(workload_cr)

        migration_trigger_cr.node.add_dependency(kb_lambda_trigger_cr)
        migration_lambda.node.add_dependency(analysis_metadata_table)
        migration_lambda.node.add_dependency(analysis_storage_bucket)
        migration_lambda.node.add_dependency(wafrReferenceDocsBucket)
