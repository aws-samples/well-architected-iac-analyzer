
# Well-Architected IaC (Infrastructure as Code) Analyzer

> [!IMPORTANT]
> **📢 AWS Ops Agent integrates with Well-Architected optimization**
>
> On December 2, 2026, AWS announced that **AWS Ops Agent** (formerly AWS DevOps Agent) integrates with **Well-Architected optimization**, a service provided by AWS Support. Well-Architected optimization is an AI-powered cloud optimization service that continuously analyzes your AWS environment and delivers personalized, prioritized recommendations across cost, security, performance, and resilience.
>
> Well-Architected optimization covers the core of what this open-source IaC Analyzer does, including on-demand architecture reviews of your AWS CloudFormation, Terraform, and AWS CDK files, and goes well beyond it:
>
> - Ongoing analysis of your live AWS environment across your AWS accounts and commercial AWS Regions, with assessments refreshed on a schedule or on demand
> - Recommendations at the resource, application, and architecture levels, prioritized against your business goals, impact, and effort
> - Cross-pillar impact and trade-off analysis for each recommendation
> - Ready-to-deploy remediation, such as updated IaC code, AWS CLI commands, and AWS Systems Manager runbooks for supported fixes
> - Guided onboarding across your AWS Organization, shareable optimization profiles, and exportable reports
> - Builds on findings from existing AWS optimization services, such as AWS Trusted Advisor
>
> **We encourage you to try Well-Architected optimization.** Get started from the [AWS Well-Architected console](https://console.aws.amazon.com/wellarchitected/home), and explore [AWS Ops Agent](https://aws.amazon.com/ops-agent/), which integrates with Well-Architected optimization to bring these recommendations into your operations workflows. Well-Architected optimization is included at no additional cost with Business+, Enterprise, and Unified Operations support plans. You can also reach out to your AWS account team to learn more.
>
> **What this means for this project:** the Well-Architected IaC Analyzer will continue to be maintained, mainly for security patching. We encourage users to try Well-Architected optimization.
>
> **Learn more:**
> - [What's New: AWS Ops Agent integrates with Well-Architected optimization](https://aws.amazon.com/about-aws/whats-new/2026/12/well-architected-optimization/)
> - [AWS Cloud Operations Blog: AWS Ops Agent: The Next Evolution of AWS DevOps Agent](https://aws.amazon.com/blogs/mt/aws-ops-agent-evolution-of-aws-devops-agent/)
> - [AWS Ops Agent](https://aws.amazon.com/ops-agent/)
> - [AWS Documentation: What is Well-Architected optimization (integrated with AWS Ops Agent)?](https://docs.aws.amazon.com/wellarchitected/latest/userguide/optimization.html)
> - [AWS Documentation: Conducting architecture reviews (IaC templates)](https://docs.aws.amazon.com/wellarchitected/latest/userguide/optimization-architecture-reviews.html)

![solutions_diagram](/assets/wa_genai_app_diagram.png)

## Description

Well-Architected Infrastructure as Code (IaC) Analyzer is a sample project that demonstrates how generative AI can be used to evaluate infrastructure code for alignment with best practices.

It features a modern web application built with React and AWS Cloudscape Design System, allowing users to upload IaC documents (e.g., AWS CloudFormation, Terraform, or AWS CDK templates), complete IaC projects (multiple files or zip archives), or architecture diagrams for assessment. The application leverages Amazon Bedrock to analyze the infrastructure against AWS Well-Architected best practices. These best practices are sourced from AWS Well-Architected whitepapers and synchronized with the Amazon Bedrock knowledge base.

This tool provides users with insights into how well their infrastructure code aligns with or deviates from established AWS best practices, offering suggestions for improving cloud architecture designs. Users can also upload supporting documents to provide additional context for more accurate analysis results. For architecture diagrams, it can even generate corresponding IaC templates following AWS best practices.

Additionally, an **interactive Analyzer Assistant chatbot** enables users to ask questions, seek clarification, and receive personalized guidance about analysis results and Well-Architected best practices.

> ***Note:** This is a sample project, for non-production usage. You should work with your security and legal teams to meet your organizational security, regulatory and compliance requirements before deployment*

## Features

- **NEW** 🎯 **Prioritization Framework with Eisenhower Matrix:**
  - Each Not Applied best practice is scored with **Criticality** (from Knowledge Base Risk Level), **Complexity** (remediation effort), and **Priority** (Immediate | Short-term | Long-term) derived via the Eisenhower Matrix
  - **New Priorities tab** visualizes every relevant, Not Applied best practice on an interactive Eisenhower-style matrix, plotted by **Risk criticality (impact)** and **Implementation effort (complexity)** across four quadrants: Quick wins, Major initiatives, Delegate, and Reconsider
  - Click any point on the matrix to open a details panel with the best practice's status reason, recommendation, and Criticality/Complexity/Priority reasons, or ask the **Analyzer Assistant** about it in one click
  - Filter the analysis by Criticality, Complexity, or Priority to focus remediation planning, and export all fields to CSV

- **NEW** 🧠 **Enhanced AI Capabilities with Latest Anthropic Models:**
  - Full support for **Claude Sonnet 5.5** (default), **Claude Opus 5.5**, **Claude Fable 5.1**, **Claude Opus 5**, **Claude Sonnet 5**, **Claude Fable 5** and **Claude Opus 4.8**
  - **Supported Claude models** leverage **Adaptive Thinking** for complex reasoning and analysis
  - **1M token context window** natively supported by Claude Sonnet 5.5, Claude Opus 5.5, Claude Fable 5.1, Claude Opus 5, Claude Sonnet 5, Claude Fable 5, and Claude Opus 4.8, enabling analysis of much larger IaC projects and architectural documentation in a single pass
  - Switch models at deployment time via the `ModelId` CloudFormation parameter or `config.ini` (e.g. `global.anthropic.claude-sonnet-5-5` (default), `global.anthropic.claude-opus-5-5`, `global.anthropic.claude-fable-5-1`, `global.anthropic.claude-opus-5`)

- 🚀 **Accelerated Analysis with Parallel Processing:**
  - Configurable batch size controls how many Well-Architected (or selected Lens) questions are processed in parallel
  - Complete full framework review up to **80% faster** compared per-question sequential processing
  - Default adjustable batch size configuration (between 1-30) balances speed and API throttling risk

- 💰 **Cost-Optimized Vector Storage with Amazon S3 Vectors:**
  - **S3 Vectors** is the default vector store for the Bedrock Knowledge Base
  - Achieve up to **80% cost reduction** compared to OpenSearch Serverless while maintaining sub-second query performance
  - OpenSearch Serverless remains available as an option for deployment

---

- **Upload and analyze Infrastructure as Code templates**:
  - CloudFormation (YAML/JSON)
  - Terraform (.tf)
  - AWS CDK (in any [supported language](https://docs.aws.amazon.com/cdk/v2/guide/languages.html))
- **Upload and analyze architecture diagrams**:
  - PNG format
  - JPEG/JPG format
- **Analyze complete IaC projects**:
  - Multiple files at once
  - ZIP archives containing infrastructure code
- **Upload and analyze architectural documentation in PDF format**:
  - PDF documents (up to 5 files, max 4.5MB each)
  - With the recent ["Citations API and PDF support for Claude models"](https://aws.amazon.com/about-aws/whats-new/2025/06/citations-api-pdf-claude-models-amazon-bedrock/), the analyzer is now able to analyze text, charts and visuals (e.g. embedded images and diagrams) from the PDF documents.
- **Interactive Analyzer Assistant chatbot**:
  - Ask questions about analysis results
  - Get detailed explanations of Well-Architected best practices
  - Receive personalized guidance for implementation
  - View conversation history with markdown support
  - Download or delete chat histories for each analysis
- **Add supporting documents** (PDF, TXT, PNG, JPEG) to provide additional context for analysis
- **Generate IaC templates** from architecture diagrams
- **Real-time analysis** against Well-Architected best practices
- **Integration with AWS Well-Architected Tool**
- **Export analysis results and recommendations**
- **Language Localization Support**:
  - Select your preferred language from the Output Language in Optional Settings menu 
  - Support for English, Japanese, Korean, Brazilian Portuguese, Spanish and French
  - Language selection affects analysis results, recommendations, and detailed explanations
  - Consistent localization across all file types (CloudFormation, Terraform, CDK, PDF documents, and architecture diagrams)
- **Multi-lens support**:
  - Analyze infrastructure against specialized Well-Architected lenses
  - Support for domain-specific lenses including Serverless, IoT, SaaS, Machine Learning, and more
  - Get tailored recommendations specific to your workload type
  - Switch between different lenses for comprehensive analysis
- **Custom Lenses support**:
  - Extend analysis beyond AWS Official Lenses with your organization's own Custom Lenses
  - Define custom pillars, questions, and best practices specific to your security policies, compliance requirements, or internal standards
  - Integrate custom lens documentation (PDF) with the Amazon Bedrock Knowledge Base for AI-powered analysis
  - See the [Custom Lenses Guide](/custom_lenses_use_case/README.md) for step-by-step instructions

- **Optional scheduled container image refresh**:
  - Keep the deployed container images patched against newly published OS and base image vulnerabilities, weekly or on demand (disabled by default)
  - An AWS CodeBuild project in your account rebuilds the images from the source you deployed and redeploys the stack, without pulling new code
  - See [Keeping the Container Images Patched](#keeping-the-container-images-patched)

<details>

<summary>Expand to see the list of supported AWS Official Lenses:</summary>

- **AWS Well-Architected Framework** (core framework)
- **Industry Lenses**:
  - Financial Services Industry
  - Healthcare Industry
  - Government
  - Mergers and Acquisitions
- **Technology Lenses**:
  - Generative AI
  - Serverless Applications
  - Machine Learning
  - IoT (Internet of Things)
  - SaaS (Software as a Service)
  - Data Analytics
  - Container Build
  - DevOps
  - Migration
  - Connected Mobility
  - SAP

</details>

![wa_aic_analyzer_screenshot_main](/assets/wa_aic_analyzer_screenshot_main.png)

![wa_aic_analyzer_screenshot_priorities](/assets/wa_aic_analyzer_screenshot_priorities.png)

![wa_aic_analyzer_screenshot_results](/assets/wa_aic_analyzer_screenshot_results.png)

![wa_aic_analyzer_screenshot_chat](/assets/wa_aic_analyzer_screenshot_chat.png)

![wa_aic_analyzer_screenshot_template_generation](/assets/wa_aic_analyzer_screenshot_template_generation.png)

## Installation and Deployment

You have three options for deploying this solution:
- Option 1: Using a CloudFormation Deployment Stack (Recommended)
- Option 2: Using a Deployment Script
- Option 3: Manual Deployment

### Option 1: Using a CloudFormation Deployment Stack (Recommended)

This option uses AWS CloudFormation to create a temporary deployment environment to deploy the Well-Architected IaC Analyzer solution. This approach doesn't require any tools to be installed on your local machine.

#### Deployment Steps

1. Download the CloudFormation template: [iac-analyzer-deployment-stack.yaml](https://github.com/aws-samples/well-architected-iac-analyzer/blob/main/cfn_deployment_stacks/iac-analyzer-deployment-stack.yaml)

2. Open the [AWS CloudFormation console](https://console.aws.amazon.com/cloudformation/home#/stacks/create?stackName=iac-analyzer-deployment-stack):
   - Make sure you are in the same AWS region where you enabled access to the LLM models

3. On the "Create stack" page:
   - Select "Upload a template file" and upload the `iac-analyzer-deployment-stack.yaml` template
   - Choose "Next"

4. On the "Specify stack details" page. Enter or change the stack name, then:
   - Change the stack parameters as needed. Check the [CloudFormation Configuration Parameters](#cloudFormation-configuration-parameters) section below for details

     - **Security Note:** By default, the stack deploys with a Public Application Load Balancer (internet-facing) with authentication enabled. For maximum security, we strongly recommend keeping authentication enabled for internet-facing deployments. If you disable authentication, your application will be publicly accessible without any security controls.

     - **Model Selection Note:** The tool currently defaults to **Claude Sonnet 5.5**. If you want to use a different model (E.g. Claude Opus 5.5, Claude Sonnet 5, Claude Fable 5.1, Claude Opus 5, Claude Fable 5 or Claude Opus 4.8), you'll need to explicitly add the model ID in the stack "Amazon Bedrock Model ID" configuration parameter. Please note that not all models are available in all AWS regions, so verify availability in your region before deployment. **Claude Fable 5.1** is an Anthropic *Covered Model*: your AWS account must first opt in to AWS review by setting the Amazon Bedrock data retention mode to `aws_review` (see [Amazon Bedrock abuse detection](https://docs.aws.amazon.com/bedrock/latest/userguide/abuse-detection.html)), and it is offered through the `us.` geographic and `global.` inference profiles only.
  
     - **Geographic and Global Cross-Region Inference Note:** The default Claude Sonnet 5.5 model ID uses a GLOBAL cross-Region inference profile (`global.anthropic.claude-sonnet-5-5`), which routes requests to any supported AWS commercial Region worldwide for optimal performance and cost savings. If your organization has data residency or compliance requirements, consider using a GEOGRAPHIC inference profile instead (e.g., "us." or "eu." prefix). For more information visit the documentation [Choosing between Geographic and Global cross-Region inference](https://docs.aws.amazon.com/bedrock/latest/userguide/cross-region-inference.html#cross-region-inference-comparison)

   - Choose "Next" until reaching the "Review" page and choose "Submit".

**The deployment process typically takes 15-20 minutes.**

> **Note:** Every deployment through `deploy-wa-analyzer.sh` (which the CloudFormation deployment stack also runs) rebuilds both container images and makes Amazon ECS replace the frontend and backend tasks, even when nothing changed and the scheduled image refresh is disabled. Running analyses, IaC document generations and chat requests are interrupted, so redeploy in a quiet window.

Once complete, you'll find a new CloudFormation stack named **WA-IaC-Analyzer-{region}-GenAIStack** containing all the deployed resources for this solution. Find the application URL in the stack outputs:
   - In the CloudFormation console, navigate to the **Outputs** tab of the stack named **WA-IaC-Analyzer-{region}-GenAIStack**
   - Look for the **FrontendURL** value

#### Post-Deployment Steps

1. If you enabled authentication with a custom domain:
   - Create a DNS record (CNAME or Alias) pointing to the ALB domain name

2. If you created a new Cognito user pool:
   - Navigate to the Amazon Cognito console
   - Find the user pool created by the stack (named "WAAnalyzerUserPool")
   - Add users who should have access to the application

3. Access your deployed application using the URL from the CloudFormation outputs (or your CNAME or Alias pointing to the ALB)

#### Troubleshooting

If you encounter issues during deployment, you can check the deployment logs in CloudWatch:

- Log Group: `iac-deployment-logs-<region>-<unique-id>`
  - This log group contains all deployment steps and actions
  - Log Stream `{instance_id}-user-data`: Contains deployment instance initialization and setup logs
  - Log Stream `{instance_id}-deploy`: Contains the complete Well-Architected IaC Analyzer deployment logs

You can also find a direct link to these logs in the Outputs tab of your CloudFormation deployment stack.

### Option 2: Using a Deployment Script

<details>

<summary>Expand this section for instructions using the deployment script:</summary>

#### Prerequisites

The following tools must be installed on your local machine:

* [Node.js](https://nodejs.org/en/download) (v18 or later) and npm
* [Python](https://www.python.org/downloads/) (v3.11 or later) and pip
* [AWS CDK CLI](https://docs.aws.amazon.com/cdk/v2/guide/cli.html)
* Either one of these container tools:
  * [Finch](https://github.com/runfinch/finch?tab=readme-ov-file#installing-finch)
  * [Docker](https://docs.docker.com/get-started/get-docker/)
* [AWS CLI](https://docs.aws.amazon.com/cli/v1/userguide/cli-chap-install.html) configured with [appropriate credentials](https://docs.aws.amazon.com/cli/v1/userguide/cli-chap-configure.html)

> **Note:** If you would like to change the default Load Balancer scheme, AI model or authentication options, check the [Configuration Options For Manual Deployments section](#configuration-options-for-manual-deployments) first before deploying.

1. Clone the Repository
```bash
git clone https://github.com/aws-samples/well-architected-iac-analyzer.git
cd well-architected-iac-analyzer
```

2. Make the deployment script executable:
```bash
chmod +x deploy-wa-analyzer.sh
```

3. Deploy with required parameters:
```bash
# Deploy using Docker
./deploy-wa-analyzer.sh -r us-west-2 -c docker

# Or deploy using Finch
./deploy-wa-analyzer.sh -r us-west-2 -c finch
```

The script will automatically:
- Check for prerequisites
- Set up the Python virtual environment
- Install all dependencies
- Deploy the CDK stack, always rebuilding both container images without the build cache
- Provide post-deployment information

After successful deployment, you can find the Application Load Balancer (ALB) DNS name in:
1. The outputs of the `deploy-wa-analyzer.sh` script
2. The outputs section of the CloudFormation stack named `WA-IaC-Analyzer-{region}-GenAIStack` in the AWS Console

> **Note:** Every deployment through `deploy-wa-analyzer.sh` (which the CloudFormation deployment stack also runs) rebuilds both container images and makes Amazon ECS replace the frontend and backend tasks, even when nothing changed and the scheduled image refresh is disabled. Running analyses, IaC document generations and chat requests are interrupted, so redeploy in a quiet window. Builds in AWS CodeBuild and in the CloudFormation deployment stack start from an empty cache and pull the current base images. On a local machine, Docker or Finch may reuse a cached base image (`--no-cache` does not force a new pull), so if you want the newest base images, pull them first with `docker pull` (or `finch pull`) for `public.ecr.aws/docker/library/node:alpine3.23` and `public.ecr.aws/docker/library/nginx:stable-alpine-slim`. `apk upgrade` runs in every build.

</details>

### Option 3: Manual Deployment

<details>

<summary>If you prefer to manually deploy step by step, expand this section for more instructions:</summary>

#### Prerequisites

The following tools must be installed on your local machine:

* [Node.js](https://nodejs.org/en/download) (v18 or later) and npm
* [Python](https://www.python.org/downloads/) (v3.11 or later) and pip
* [AWS CDK CLI](https://docs.aws.amazon.com/cdk/v2/guide/cli.html)
* Either one of these container tools:
  * [Finch](https://github.com/runfinch/finch?tab=readme-ov-file#installing-finch)
  * [Docker](https://docs.docker.com/get-started/get-docker/)
* [AWS CLI](https://docs.aws.amazon.com/cli/v1/userguide/cli-chap-install.html) configured with [appropriate credentials](https://docs.aws.amazon.com/cli/v1/userguide/cli-chap-configure.html)

> **Note:** If you would like to change the default Load Balancer scheme, AI model or authentication options, check the [Configuration Options For Manual Deployments section](#configuration-options-for-manual-deployments) first before deploying.

1. Clone the Repository
```bash
git clone https://github.com/aws-samples/well-architected-iac-analyzer.git
cd well-architected-iac-analyzer
```

2. Set Up Python Virtual Environment
```bash
# Create virtual environment
python -m venv .venv

# Activate virtual environment
# On Linux/macOS:
source .venv/bin/activate
# On Windows:
.venv\Scripts\activate

# Verify you're in the virtual environment
# You should see (.venv) at the beginning of your prompt
```

3. Install Dependencies

Install Python dependencies:
```bash
pip3 install -r requirements.txt
```

Install CDK dependencies:
```bash
npm install
```

Install Frontend dependencies:
```bash
cd ecs_fargate_app/frontend
npm install
cd ../..
```

Install Backend dependencies:
```bash
cd ecs_fargate_app/backend
npm install
cd ../..
```

4. Deploy the Stack

Set the AWS region and ignore ECR credentials storage during CDK deployment:
```bash
export CDK_DEPLOY_REGION=us-west-2
export AWS_ECR_IGNORE_CREDS_STORAGE=true
```

Set the container runtime:
```bash
export CDK_DOCKER=finch  # For Finch

# OR

export CDK_DOCKER=docker # For Docker
```

Bootstrap CDK (if not already done):
```bash
cdk bootstrap
```

Deploy the stack:
```bash
cdk deploy -c image_refresh_token=$(date -u +%Y%m%dT%H%M%SZ)
```

> **Note:** The optional `image_refresh_token` context value (any value that is unique per deployment) rebuilds both container images without the local build cache, even if their source did not change, so `apk upgrade` and the dependency installation run again. Amazon ECS then replaces the running tasks, which interrupts running analyses. On a local machine, Docker or Finch may reuse a cached base image (`--no-cache` does not force a new pull), so if you want the newest base images, pull them first with `docker pull` (or `finch pull`) for `public.ecr.aws/docker/library/node:alpine3.23` and `public.ecr.aws/docker/library/nginx:stable-alpine-slim`. `apk upgrade` runs in every build. It is recommended on every deployment, and especially if you enabled the [scheduled image refresh](#keeping-the-container-images-patched): without it, a deployment of unchanged source can roll the ECS services back to images that are older than the last refresh. A plain `cdk deploy` (without the token) keeps the previous behavior.

After successful deployment, you can find the Application Load Balancer (ALB) DNS name in:
1. The outputs of the `cdk deploy` command
2. The outputs section of the CloudFormation stack named `WA-IaC-Analyzer-{region}-GenAIStack` in the AWS Console

</details>

## CloudFormation Configuration Parameters

<details>

<summary>The deployment stack template provides a comprehensive set of configuration options organized into parameter groups. Expand this to see more details:</summary>

### Global Settings

- **Deploy with internet-facing Application Load Balancer?** (`PublicLoadBalancer`)
  - `True` (Default): Deploys an internet-facing load balancer accessible from the internet
  - `False`: Deploys an internal load balancer accessible only within your VPC network
  - **Access considerations for internal load balancers**: To access an internal load balancer, you'll need network connectivity to the deployed VPC via:
    * VPC peering
    * VPN connection
    * AWS Direct Connect
    * Other network connectivity solutions
  - ⚠️ **Security Warning**: By default, authentication is enabled for secure access. If you disable authentication while using a public load balancer (`True`), your application will be publicly accessible without any security controls. We strongly recommend keeping authentication enabled for public-facing deployments.

- **Amazon Bedrock Model ID** (`ModelId`)
  - Default: `global.anthropic.claude-sonnet-5-5` (Claude Sonnet 5.5)
  - You can specify an alternative [Bedrock model ID](https://docs.aws.amazon.com/bedrock/latest/userguide/model-ids.html#model-ids-arns) if needed
  - **Note**: This application has been primarily tested with Anthropic models (Claude Sonnet 5.5, Claude Opus 5.5, Claude Fable 5.1, Claude Opus 5, Claude Sonnet 5, Claude Fable 5 and Claude Opus 4.8). While other Bedrock models may work, using different models might lead to unexpected results.
  - **Claude Sonnet 5.5** (`global.anthropic.claude-sonnet-5-5`, default): Adaptive Thinking (on by default; no thinking configuration is sent) with high effort. Natively supports 1M token context window.
  - **Claude Opus 5.5** (`global.anthropic.claude-opus-5-5`): Always-on Adaptive Thinking (cannot be disabled; no thinking configuration is sent) with medium effort, the model's default and Anthropic's recommended starting point. Natively supports 1M token context window.
  - **Claude Fable 5.1** (`global.anthropic.claude-fable-5-1`): Always-on Adaptive Thinking (no thinking configuration is sent) with high effort. Natively supports 1M token context window. *Covered Model*: requires the `aws_review` data retention opt-in (see the Model Selection Note above) and is available via `us.`/`global.` inference profiles only.
  - **Claude Opus 5** (`global.anthropic.claude-opus-5`): Adaptive Thinking (on by default) with high effort. Natively supports 1M token context window.
  - **Claude Fable 5 and Sonnet 5**: Uses always-on Adaptive Thinking (no thinking configuration is sent) with high effort. Natively supports 1M token context window.
  - **Claude Opus 4.8 / 4.7 models**: Use Adaptive Thinking with xhigh effort for complex reasoning and analysis. Natively support 1M token context window.
  - **Claude 4.6 models**: Use Adaptive Thinking with high effort for complex reasoning and analysis. Natively support 1M token context window.
  - **Claude 4.5 models**: Use Extended Thinking with budget tokens for enhanced analysis.

- **Analysis Batch Size** (`BatchSize`)
  - Default: `5`
  - Range: 1-30
  - Controls how many Well-Architected questions are processed in parallel during analysis
  - **Lower values (1-3)**: More conservative approach, reduces the risk of API throttling
  - **Higher values (6-30)**: Faster processing, but may increase the risk of API throttling (values above 12 typically require raised Amazon Bedrock requests/tokens-per-minute quotas for the selected model)
  - **Recommendation**: Start with the default value of 5 and adjust based on your experience with API throttling

### Container Image Refresh Settings

- **Scheduled Container Image Refresh** (`ScheduledImageRefresh`)
  - `disabled` (Default): No additional resources are created
  - `manual`: Creates an AWS CodeBuild project that you start on demand to rebuild the container images and redeploy the solution
  - `weekly`: Same as `manual`, plus an Amazon EventBridge rule that starts the refresh on the **Image Refresh Schedule**
  - See [Keeping the Container Images Patched](#keeping-the-container-images-patched) for what a refresh does and does not do

- **Image Refresh Schedule (UTC)** (`ImageRefreshSchedule`)
  - Default: `cron(0 4 ? * SUN *)` (every Sunday at 04:00 UTC)
  - Any Amazon EventBridge [schedule expression](https://docs.aws.amazon.com/eventbridge/latest/userguide/eb-scheduled-rule-pattern.html) (`cron(...)` or `rate(...)`, e.g. `rate(7 days)`). Only used when `ScheduledImageRefresh` is `weekly`

### Authentication Settings

- **Enable Authentication** (`Authentication`)
  - `True` (Default): Enables authentication via the selected method
  - `False` (Not Recommended): No authentication required to access the application

- **Authentication Method** (`AuthType`)
  - `new-cognito` (Default): Creates a new Amazon Cognito user pool
  - `existing-cognito`: Uses an existing Amazon Cognito user pool
  - `oidc`: Uses an OpenID Connect provider (Auth0, Okta, etc.)
  - `none` (Not Recommended): No authentication

- **SSL Certificate ARN** (`CertificateArn`)
  - Required when `Authentication` is set to `True`
  - Format: `arn:aws:acm:region:account:certificate/certificate-id`
  - **Important**: Before enabling authentication, you must have a valid AWS Certificate Manager (ACM) certificate covering the DNS domain name that you plan to use for accessing the application

### Authentication-Specific Settings

#### New Cognito User Pool Settings
These parameters are required when `AuthType` is set to `new-cognito`:

- **Cognito Domain Prefix** (`CognitoDomainPrefix`)
  - A unique prefix for your Cognito domain (e.g., `wa-analyzer`)
  - The resulting domain will be: `your-prefix.auth.region.amazoncognito.com`

- **Allowed Callback URLs** (`CallbackUrls`)
  - Comma-separated list of URLs where users will be redirected after signing in
  - Must include the URL you'll use to access the application, followed by `/oauth2/idpresponse`
  - Example: `https://wa-analyzer.example.com/oauth2/idpresponse`

- **Logout Redirect URL** (`LogoutUrl`)
  - URL where users will be redirected after signing out
  - Example: `https://wa-analyzer.example.com`

#### Existing Cognito User Pool Settings
These parameters are required when `AuthType` is set to `existing-cognito`:

- **Existing Cognito User Pool ARN** (`ExistingUserPoolArn`)
  - ARN of your existing Cognito user pool
  - Format: `arn:aws:cognito-idp:region:account:userpool/pool-id`

- **Existing Cognito Client ID** (`ExistingUserPoolClientId`)
  - The client ID from your existing Cognito user pool

- **Existing Cognito Domain** (`ExistingUserPoolDomain`)
  - The domain of your existing Cognito user pool
  - Can be a Cognito prefix domain: `your-prefix.auth.region.amazoncognito.com`
  - Or a custom domain: `auth.your-domain.com`

- **Existing Cognito Logout URL** (`ExistingCognitoLogoutUrl`)
  - The URL users are redirected to after signing out
  - Example: `https://wa-analyzer.example.com`

#### OpenID Connect (OIDC) Settings
These parameters are required when `AuthType` is set to `oidc`:

- **OIDC Issuer URL** (`OidcIssuer`)
  - The issuer URL for your OIDC provider
  - Example for Auth0: `https://your-tenant.us.auth0.com/authorize`

- **OIDC Client ID** (`OidcClientId`)
  - The client ID from your OIDC provider

- **OIDC Authorization Endpoint URL** (`OidcAuthorizationEndpoint`)
  - The authorization endpoint of your OIDC provider
  - Example for Auth0: `https://your-tenant.us.auth0.com/authorize`

- **OIDC Token Endpoint URL** (`OidcTokenEndpoint`)
  - The token endpoint of your OIDC provider
  - Example for Auth0: `https://your-tenant.us.auth0.com/oauth/token`

- **OIDC User Info Endpoint URL** (`OidcUserInfoEndpoint`)
  - The user info endpoint of your OIDC provider
  - Example for Auth0: `https://your-tenant.us.auth0.com/userinfo`

- **OIDC Logout URL** (`OidcLogoutUrl`)
  - The URL for logging out users
  - Example for Auth0: `https://your-tenant.us.auth0.com/v2/logout?client_id=your-client-id&returnTo=https://wa-analyzer.example.com`

> **Important OIDC Note**: Before deploying with OIDC authentication, you must create a secret in AWS Secrets Manager named `WAIaCAnalyzerOIDCSecret` containing your OIDC client secret in the same region where you'll deploy the stack:
> ```bash
> # Using AWS CLI
> aws secretsmanager create-secret \
>   --name WAIaCAnalyzerOIDCSecret \
>   --secret-string "your-oidc-client-secret" \
>   --region <aws-region>
> ```

</details>

## Configuration Options For Manual Deployments

<details>

<summary>If you are following either the Option 2 or 3 for deploying the solution, configuration parameters are managed from the `config.ini` file. Expand this section to learn more:</summary>

### Model Selection

If you want to use a different model than the default Claude Sonnet 5.5, update the config.ini with the correct [model ID](https://docs.aws.amazon.com/bedrock/latest/userguide/model-ids.html#model-ids-arns):
```ini
[settings]
model_id = global.anthropic.claude-sonnet-5-5
```

> **Note:** This application has been primarily tested with Anthropic models (Claude Sonnet 5.5, Claude Opus 5.5, Claude Fable 5.1, Claude Opus 5, Claude Sonnet 5, Claude Fable 5, and Claude Opus 4.8). While other Bedrock models may work, using different models might lead to unexpected results. The default model ID is set to `global.anthropic.claude-sonnet-5-5` (Claude Sonnet 5.5), which uses Adaptive Thinking (on by default) with high effort and natively supports a 1M token context window. Claude Opus 5.5 (`global.anthropic.claude-opus-5-5`) uses always-on Adaptive Thinking with medium effort (its default) and natively supports a 1M token context window. Claude Fable 5.1 (`global.anthropic.claude-fable-5-1`), Claude Fable 5 and Sonnet 5 use always-on Adaptive Thinking with high effort and natively support a 1M token context window. Claude Opus 5 (`global.anthropic.claude-opus-5`) uses Adaptive Thinking (on by default) with high effort and natively supports a 1M token context window. Claude Opus 4.8 and 4.7 models use Adaptive Thinking with xhigh effort and natively support 1M token context window. Claude 4.6 models use Adaptive Thinking with high effort and natively support 1M token context window, while Claude 4.5 models use Extended Thinking with budget tokens. Claude Fable 5.1 is an Anthropic *Covered Model*: your account must first opt in to AWS review (Bedrock data retention mode `aws_review`, see [Amazon Bedrock abuse detection](https://docs.aws.amazon.com/bedrock/latest/userguide/abuse-detection.html)) and it is offered via the `us.`/`global.` inference profiles only.

### Batch Size Configuration

The batch size controls how many Well-Architected questions are processed in parallel during analysis. You can adjust this value in the config.ini file:

```ini
[settings]
batch_size = 5
```

**Guidelines:**
- **Default value**: 5 (recommended for most use cases)
- **Lower values (1-3)**: More conservative, reduces API throttling risk
- **Higher values (6-30)**: Faster processing, but may increase throttling risk (values above 12 typically require raised Amazon Bedrock quotas for the selected model)

If you experience API throttling errors during analysis, consider reducing the batch_size value. 

### Scheduled Container Image Refresh

Optionally create an in-account mechanism that rebuilds the container images with the latest base images and OS packages and redeploys the stack, weekly or on demand (see [Keeping the Container Images Patched](#keeping-the-container-images-patched)):

```ini
[settings]
# disabled (default), manual or weekly
scheduled_image_refresh = weekly
# EventBridge schedule expression (UTC), only used when scheduled_image_refresh = weekly
image_refresh_schedule = cron(0 4 ? * SUN *)
```

If these keys are missing (for example in an older `config.ini`), the refresh is disabled.

### Load Balancer Scheme Selection

By default, this project will deploy the Load Balancer scheme as [**internet-facing**](https://docs.aws.amazon.com./elasticloadbalancing/latest/userguide/how-elastic-load-balancing-works.html#load-balancer-scheme) **(Public load balancer)**, making it accessible from the internet.

If you need to change the load balancer scheme to [**internal**](https://docs.aws.amazon.com./elasticloadbalancing/latest/userguide/how-elastic-load-balancing-works.html#load-balancer-scheme), you can modify the `public_load_balancer` parameter in the config.ini file:
```ini
[settings]
public_load_balancer = False
```

To access an internal load balancer, you will need to be in the private network connected to the deployed VPC, either via:
* VPC peering
* VPN
* AWS Direct Connect
* Other network connectivity solutions

⚠️ **Security Warning**: The load balancer is **internet-facing** by default with authentication enabled for security. We strongly recommend keeping authentication enabled for internet-facing deployments. If you disable authentication (by setting `authentication = False`), the application and all its functionalities will be accessible directly through the Internet without any security controls. Proceed with caution and understand the security implications.

### Authentication Options

> **Note:** Before defining authentication settings, make sure you have a valid AWS Certificate Manager (ACM) certificate covering the DNS domain name (CNAME or Alias) that you plan to use to point to this application's ALB.
>
> **For Example:**
> * If you own the domain `*.example.com`
> * And you plan to access the application via `wa-analyzer.example.com` (with a CNAME or Alias pointing to the ALB deployed by this stack)
> * You must first [create or import a certificate in ACM](https://docs.aws.amazon.com/acm/latest/userguide/gs.html) that covers either:
>   * `*.example.com`, or
>   * `wa-analyzer.example.com`
> * Then, you can add the certificate's ARN in the `certificate_arn` parameter below when deploying the stack

The application can be deployed with different authentication configurations managed via the config.ini file.

**A. New Cognito User Pool (Default Deployment)**
- HTTPS listener with AWS Cognito authentication
- Creates a new Cognito user pool
- Self-signup disabled by default
- Example settings in config.ini:
  ```ini
  # In below example, "wa-analyzer.example.com" is the DNS alias that you would create pointing to the ALB deployed by this CDK stack
  authentication = True
  auth_type = new-cognito
  certificate_arn = arn:aws:acm:region:account:certificate/certificate-id
  cognito_domain_prefix = your-domain-prefix
  allback_urls = https://wa-analyzer.example.com/oauth2/idpresponse
  logout_url = https://wa-analyzer.example.com
  ```

**B. Existing Cognito User Pool**
- HTTPS listener with existing AWS Cognito authentication
- Uses an existing Cognito user pool
- Example settings in config.ini:
  ```ini
  # In below example, "wa-analyzer.example.com" is the DNS alias that you would create pointing to the ALB deployed by this CDK stack
  authentication = True
  auth_type = existing-cognito
  certificate_arn = arn:aws:acm:region:account:certificate/certificate-id
  existing_user_pool_arn = arn:aws:cognito-idp:<aws-region>:<aws-account-id>:userpool/<user-pool-id>
  existing_user_pool_client_id = <user-pool-client-id>
  existing_user_pool_domain = <your-existing-cognito-domain-prefix>.auth.<aws-region>.amazoncognito.com # Example using Cognito prefix domain: https://docs.aws.amazon.com/cognito/latest/developerguide/cognito-user-pools-assign-domain-prefix.html
  # Or; existing_user_pool_domain = wa-analyzer-auth.example.com # Example of custom domain (e.g. wa-analyzer-auth.example.com): https://docs.aws.amazon.com/cognito/latest/developerguide/cognito-user-pools-add-custom-domain.html)
  existing_cognito_logout_url = https://wa-analyzer.example.com
  ```

**C. OpenID Connect (OIDC)**
- HTTPS listener with OIDC authentication
- Compatible with any OIDC-compliant identity provider

**D. No Authentication (Not Recommended)**
- HTTP listener only
- Can be deployed as public or private ALB
- Example settings in config.ini:
  ```ini
  authentication = False
  auth_type = none
  ```

If you plan to use OIDC authentication (`auth_type = oidc`), follow these steps:

1. **Before deployment**, create a secret in AWS Secrets Manager named `WAIaCAnalyzerOIDCSecret` containing your OIDC client secret **before** deploying the stack. The secret must be created in the same AWS region where you plan to deploy the stack:
   ```bash
   # Using AWS CLI
   aws secretsmanager create-secret \
     --name WAIaCAnalyzerOIDCSecret \
     --secret-string "your-oidc-client-secret" \
     --region <aws-region>

   # Or you can create it via the AWS Console:
   # 1. Go to AWS Secrets Manager console
   # 2. Choose "Store a new secret"
   # 3. Choose "Other type of secret"
   # 4. Enter your OIDC client secret as a plaintext value
   # 5. Set the secret name exactly as: WAIaCAnalyzerOIDCSecret
   # 6. Do not add any automatic rotation
   # 7. Complete the secret creation
   ```

2. Configure OIDC settings in config.ini:
   ```ini
   # Below is an example when using Okta as your OIDC IdP, refer to the config.ini file for more examples. 
   # In below example, "wa-analyzer.example.com" is the DNS alias that you would create pointing to the ALB deployed by this CDK stack
   authentication = True
   auth_type = oidc
   certificate_arn = arn:aws:acm:region:account:certificate/certificate-id
   oidc_issuer = https://<okta-tenant-id>.us.auth0.com/authorize
   oidc_client_id = <okta-client-id>
   oidc_authorization_endpoint = https://<okta-tenant-id>.us.auth0.com/authorize
   oidc_token_endpoint = https://<okta-tenant-id>.us.auth0.com/oauth/token
   oidc_user_info_endpoint = https://<okta-tenant-id>.us.auth0.com/userinfo
   oidc_logout_url = https://<okta-tenant-id>.us.auth0.com/v2/logout?client_id=<oidc-client-id>&returnTo=https://wa-analyzer.example.com (# Refer to https://auth0.com/docs/authenticate/login/logout)
   ```

</details>

## Keeping the Container Images Patched

The frontend (nginx) and backend (Node.js) container images are built during deployment, including an `apk upgrade` that applies the latest Alpine Linux package updates. CDK reuses an existing image as long as the source it is built from does not change, so the running images do not pick up base image or OS security patches that are published after your deployment.

To keep them patched against newly published OS and base image vulnerabilities, enable the optional **scheduled image refresh** with the `ScheduledImageRefresh` CloudFormation parameter or the `scheduled_image_refresh` setting in `config.ini`:

| Value | Behavior |
|-------|----------|
| `disabled` (default) | Nothing is created. The images are rebuilt only when you redeploy the solution (`deploy-wa-analyzer.sh` and the CloudFormation deployment stack always rebuild them, see below). |
| `manual` | Creates the AWS CodeBuild project `WA-IaC-Analyzer-{region}-GenAIStack-ImageRefresh`, which you start on demand. |
| `weekly` | Same as `manual`, plus an Amazon EventBridge rule that starts the refresh on `ImageRefreshSchedule` / `image_refresh_schedule` (default `cron(0 4 ? * SUN *)`, every Sunday at 04:00 UTC). |

To change the setting later, deploy the solution again with the new value. Setting it back to `disabled` removes the CodeBuild project and the schedule.

**What a refresh does**
- Rebuilds both container images, without a build cache, from a snapshot of the source code and `config.ini` that you deployed, so they get the latest base images and OS packages. The snapshot only contains `app.py`, `cdk.json`, `config.ini`, `requirements.txt` and the `ecs_fargate_app` directory (no `node_modules`, build output, caches, dotfiles such as `.env`, or `*.pem`, `*.key` and `id_rsa*` key files). Untracked files under `ecs_fargate_app` are included too, so don't keep secrets in that directory. Every deployment copies it into a dedicated S3 bucket of the stack that only the snapshot copy function can write to, and CodeBuild builds from that copy.
- Redeploys the `WA-IaC-Analyzer-{region}-GenAIStack` stack with `cdk deploy`, using the CDK bootstrap roles of your account. Amazon ECS then replaces the frontend and backend tasks with the new images.
- Builds on the same CPU architecture as your original deployment, so the Fargate architecture never changes.

**What a refresh does not do**
- It never pulls new code from GitHub and does not change the deployed application version or settings. This is deliberate: it only redeploys what you already reviewed and deployed, including your own changes or fork.
- It does not update application dependencies (the npm packages are installed from the pinned lock files) or bring new features and fixes from this repository. Those still require a normal deployment (CloudFormation deployment stack, `deploy-wa-analyzer.sh` or `cdk deploy`), which also updates the snapshot used by the next refresh.

**Considerations**
- **Interruptions:** while ECS replaces the tasks, running analyses, IaC document generations and chat requests are interrupted (stored results are kept). Schedule the refresh in a quiet window and avoid starting it while users are working.
- **Container image storage:** each refresh pushes two new images to the CDK assets Amazon ECR repository (`cdk-<qualifier>-container-assets-<account>-<region>`), which adds storage cost over time. You can remove images that the stack no longer uses, but never delete the images referenced by the current ECS task definitions.
- **Deployment side effects and cost:** like every deployment of this stack, a refresh also re-runs the Knowledge Base synchronizer. Each refresh is billed as [AWS CodeBuild](https://aws.amazon.com/codebuild/pricing/) build minutes.
- **Base image pulls:** the base images are pulled anonymously from the Amazon ECR Public mirror of Docker Official Images (`public.ecr.aws/docker/library/...`, the same images as on Docker Hub), which avoids the Docker Hub anonymous pull rate limits. If a pull is throttled anyway, start the refresh again later.
- **Arm64 deployments:** if you deployed from an arm64 machine (for example Apple silicon), the images and the refresh build are arm64. Arm CodeBuild environments are not available in every AWS Region (see [compute types](https://docs.aws.amazon.com/codebuild/latest/userguide/build-env-ref-compute-types.html)).
- **Access:** anyone who can start or update the CodeBuild project (`codebuild:StartBuild`, `codebuild:UpdateProject`) or write to the snapshot bucket (for example by changing its bucket policy) can run code with the permissions of the CDK deploy role. Restrict these permissions to administrators of this solution.
- **KMS-encrypted CDK bootstrap bucket:** the snapshot is copied from the CDK assets bucket by the same kind of CDK copy function that already uploads the Well-Architected documents, so it needs no extra permissions. With the default bootstrap encryption or a key created with `cdk bootstrap --bootstrap-customer-key`, no action is needed. If you bootstrapped with your own key (`--bootstrap-kms-key-id`), its key policy must allow the copy functions of this stack to decrypt, as for any CDK asset this stack deploys. CodeBuild itself only reads the stack's own SSE-S3 encrypted snapshot bucket.
- **Redeploying:** Every deployment through `deploy-wa-analyzer.sh` (which the CloudFormation deployment stack also runs) rebuilds both container images and makes Amazon ECS replace the frontend and backend tasks, even when nothing changed and the scheduled image refresh is disabled. Running analyses, IaC document generations and chat requests are interrupted, so redeploy in a quiet window. This is intended: every deployment picks up the latest OS packages. Builds in AWS CodeBuild and in the CloudFormation deployment stack start from an empty cache and pull the current base images. On a local machine, Docker or Finch may reuse a cached base image (`--no-cache` does not force a new pull), so if you want the newest base images, pull them first with `docker pull` (or `finch pull`) for `public.ecr.aws/docker/library/node:alpine3.23` and `public.ecr.aws/docker/library/nginx:stable-alpine-slim`. `apk upgrade` runs in every build. If you deploy with `cdk deploy`, also pass `-c image_refresh_token=$(date -u +%Y%m%dT%H%M%SZ)`, otherwise a deployment of unchanged source can roll the ECS services back to images that are older than the last refresh.

**Starting a refresh on demand**

Only one refresh runs at a time. If the schedule fires while another refresh is running, EventBridge retries the scheduled start at most twice within one hour and then skips that run until the next scheduled time. Use one of these options:
1. **AWS console:** open the `ImageRefreshConsoleUrl` output of the `WA-IaC-Analyzer-{region}-GenAIStack` stack and choose **Start build**.
2. **AWS CLI:** run the command from the `ImageRefreshStartCommand` stack output, for example:
   ```bash
   aws codebuild start-build --project-name WA-IaC-Analyzer-us-west-2-GenAIStack-ImageRefresh --region us-west-2
   ```
3. **Helper script** (requires only the AWS CLI):
   ```bash
   chmod +x trigger-image-refresh.sh
   # Start a refresh and print the build ID and console link
   ./trigger-image-refresh.sh -r us-west-2
   # Start a refresh and wait until it finishes (exits with a non-zero status if it fails)
   ./trigger-image-refresh.sh -r us-west-2 -w
   # Stack deployed under another name (for example with `cdk deploy` without CDK_DEPLOY_REGION)
   ./trigger-image-refresh.sh -r us-west-2 -s WA-IaC-Analyzer-default-GenAIStack -w
   ```
   By default the script uses the stack name `WA-IaC-Analyzer-<region>-GenAIStack`; use `-s <stack-name>` to override it.

The build logs are available in the CodeBuild console and in the CloudWatch Logs log group `/aws/codebuild/WA-IaC-Analyzer-{region}-GenAIStack-ImageRefresh`, which the stack manages: logs are kept for 3 months, and the log group is deleted when you disable the refresh or delete the stack.

## Clean up

You have two options to remove all resources created by this solution:

### Option 1 - Using AWS Console (Recommended)

1. Open the CloudFormation console
2. Find and delete the stack named `WA-IaC-Analyzer-{region}-GenAIStack`

### Option 2 - Using the Destroy Script

<details>

<summary>Only use this clean up option if you followed either Option 2 or 3 when deploying the solution. Expand for more details:</summary>:

1. Make the destroy script executable:
```bash
chmod +x destroy-wa-analyzer.sh
```

2. Run the script with required parameters. Make sure to use the same region where you deployed the stack:
```bash
# Clean up using Docker
./destroy-wa-analyzer.sh -r us-west-2 -c docker

# Or clean up using Finch
./destroy-wa-analyzer.sh -r us-west-2 -c finch
```

The script will automatically:
- Verify prerequisites
- Set up the necessary environment
- Destroy all resources in the stack

</details>

# Local Development

For development purposes, you can run the application locally using either Finch or Docker containers. This allows you to make changes to the code and see them reflected immediately without having to deploy code changes into your AWS stack.

### Prerequisites for Local Development

In addition to the main prerequisites, ensure you have:
* Either Finch or Docker installed and running
* AWS credentials configured with access to required services
* Access to Amazon Bedrock service and the required models (as described in the main Prerequisites section)

### Setting up Required AWS Resources

> **Note for Existing Stack Users**: If you have already deployed this CDK stack in your AWS account, you can skip the manual resource creation steps below. Instead:
> 1. Go to the CloudFormation console and find your stack (it starts with "WA-IaC-Analyzer-")
> 2. In the "Outputs" tab of the CDK CloudFormation stack, find:
>    - `KnowledgeBaseID`: Use this value for KNOWLEDGE_BASE_ID in your .env file (for "Setting up Local Development Environment" section below)
>    - `WellArchitectedDocsS3Bucket`: Use this value for WA_DOCS_S3_BUCKET in your .env file (for "Setting up Local Development Environment" section below)
>    - `LensMetadataTableName`: Use this value for LENS_METADATA_TABLE in your .env file (for "Setting up Local Development Environment" section below)
>    - `AnalysisStorageBucketName`: Use this value for ANALYSIS_STORAGE_BUCKET in your .env file (for "Setting up Local Development Environment" section below)
>    - `AnalysisMetadataTableName`: Use this value for ANALYSIS_METADATA_TABLE in your .env file (for "Setting up Local Development Environment" section below)
> 
> If you haven't deployed the stack yet, follow the steps below:

To simplify setup for development, you can deploy just the required Knowledge Base and Storage layer components:

1. Navigate to the local development directory:
   ```bash
   cd local_development
   ```

2. Set Up Python Virtual Environment
   ```bash
   # Create virtual environment
   python -m venv .venv

   # Activate virtual environment
   # On Linux/macOS:
   source .venv/bin/activate
   # On Windows:
   .venv\Scripts\activate

   # Verify you're in the virtual environment
   # You should see (.venv) at the beginning of your prompt
   ```

3. Install the required dependencies:
   ```bash
   pip3 install -r requirements.txt
   ```

4. Deploy the KB storage stack:
   ```bash
   # Set your preferred AWS region
   export CDK_DEPLOY_REGION=us-west-2 # Or your preferred region where you have enabled the LLM models
   export CDK_DOCKER=finch # Or docker 
   
   # Bootstrap CDK (if you haven't done this before)
   cdk bootstrap
   
   # Deploy the dev stack (which only deploys Bedrock KB and storage layer resources)
   cdk deploy --require-approval never
   ```

5. After deployment completes, note the outputs from the CloudFormation stack:
   - `KnowledgeBaseID`: Use for KNOWLEDGE_BASE_ID in your .env file in the following section.
   - `WellArchitectedDocsS3Bucket`: Use for WA_DOCS_S3_BUCKET in your .env file in the following section.
   - `LensMetadataTableName`: Use for LENS_METADATA_TABLE in your .env file in the following section.
   - `AnalysisStorageBucketName`: Use for ANALYSIS_STORAGE_BUCKET in your .env file in the following section.
   - `AnalysisMetadataTableName`: Use for ANALYSIS_METADATA_TABLE in your .env file in the following section.

### Setting up Local Development Environment

1. Create a `.env` file in the root directory with the following variables:
```ini
# AWS Authentication
AWS_REGION=your-aws-region-key
AWS_ACCESS_KEY_ID=your-access-key
AWS_SECRET_ACCESS_KEY=your-secret-key
AWS_SESSION_TOKEN=your-session-token

# Well-Architected Framework Resources
WA_DOCS_S3_BUCKET=your-knowledgebase-source-bucket-name
LENS_METADATA_TABLE=your-lens-metadata-table-name
KNOWLEDGE_BASE_ID=your-kb-id
MODEL_ID=global.anthropic.claude-sonnet-5-5

# Analysis Configuration
BATCH_SIZE=5

# Storage Configuration
STORAGE_ENABLED=true
ANALYSIS_STORAGE_BUCKET=your-analysis-storage-bucket-name
ANALYSIS_METADATA_TABLE=your-analysis-metadata-table-name
```

> **Security Note**: It is encouraged the use of temporary credentials (including AWS_SESSION_TOKEN) when running the application locally. More details in [Temporary security credentials in IAM](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_temp.html). Temporary credentials have a limited lifetime and automatically expire, providing an additional layer of security.

2. Make the development script executable:
```bash
# Make sure you are in the root directory of this project
chmod +x dev.sh
```

3. Start the development environment using either Docker or Finch:
```bash
# Using Docker
./dev.sh -c docker -up

# Or using Finch
./dev.sh -c finch -up
```

This will:
- Build and start the frontend container (available at http://localhost:8080)
- Build and start the backend container (available at http://localhost:3000)
- Enable hot reloading for both frontend and backend changes
- Mount source code directories as volumes for immediate updates

4. To stop the development environment:
```bash
# Using Docker
./dev.sh -c docker -down

# Or using Finch
./dev.sh -c finch -down
```

### Development Commands Reference

```bash
# Start development environment
./dev.sh -c <container_tool> -up

# Stop development environment
./dev.sh -c <container_tool> -down

# Show help and usage information
./dev.sh -h
```

Where `<container_tool>` is either `docker` or `finch`.

## Contributing

See [CONTRIBUTING](CONTRIBUTING.md#security-issue-notifications) for more information.

Want to add support for a new language? Check out our [localization guide](/localization/README.md) for step-by-step instructions.

## License

This library is licensed under the MIT-0 License. See the LICENSE file.
