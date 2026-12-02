#!/bin/bash

# Starts an on-demand container image refresh of a deployed Well-Architected IaC Analyzer stack.
# Requires the stack to be deployed with "scheduled_image_refresh = manual" or "weekly" in config.ini.

# 1. Make the script executable:
# ```bash
# chmod +x trigger-image-refresh.sh
# ```

# 2. Start an image refresh (add -w to wait until it finishes):
# ```bash
# ./trigger-image-refresh.sh -r us-west-2 -w
# ```

# 3. Show help:
# ```bash
# ./trigger-image-refresh.sh -h
# ```

# Exit on error
set -e

# Seconds between two build status checks when waiting (-w)
POLL_INTERVAL_SECONDS=${POLL_INTERVAL_SECONDS:-30}

# Print script usage
print_usage() {
    echo "Usage: ./trigger-image-refresh.sh -r region [-s stack_name] [-w]"
    echo ""
    echo "Required Options:"
    echo "  -r    AWS Region where the stack is deployed"
    echo ""
    echo "Additional Options:"
    echo "  -s    Stack name (default: WA-IaC-Analyzer-<region>-GenAIStack). Use it for stacks deployed"
    echo "        without CDK_DEPLOY_REGION, e.g. WA-IaC-Analyzer-default-GenAIStack"
    echo "  -w    Wait for the image refresh to finish (exits with a non-zero status if it fails)"
    echo "  -h    Show this help message"
    echo ""
    echo "Example:"
    echo "  ./trigger-image-refresh.sh -r us-east-1"
    echo "  ./trigger-image-refresh.sh -r us-east-1 -w"
    echo "  ./trigger-image-refresh.sh -r us-east-1 -s WA-IaC-Analyzer-default-GenAIStack -w"
}

# Parse command line arguments
WAIT_FOR_BUILD=false
STACK_NAME=""
while getopts "r:s:wh" flag; do
    case "${flag}" in
        r) REGION=${OPTARG};;
        s) STACK_NAME=${OPTARG};;
        w) WAIT_FOR_BUILD=true;;
        h) print_usage
           exit 0;;
        *) print_usage
           exit 1;;
    esac
done

# Validate region is provided
if [ -z "$REGION" ]; then
    echo "❌ Error: Region (-r) is required"
    print_usage
    exit 1
fi

# Default stack name used by the deployment scripts and the CloudFormation deployment stack
STACK_NAME=${STACK_NAME:-"WA-IaC-Analyzer-${REGION}-GenAIStack"}

# Function to check prerequisites
check_prerequisites() {
    echo "📋 Checking prerequisites..."

    if ! command -v aws &> /dev/null; then
        echo "❌ aws is required but not installed"
        exit 1
    fi
    echo "✅ aws is installed"

    if ! aws sts get-caller-identity &> /dev/null; then
        echo "❌ AWS credentials not configured"
        exit 1
    fi
    echo "✅ AWS credentials configured"
}

# Function to read the image refresh CodeBuild project name from the stack outputs
get_project_name() {
    if ! PROJECT_NAME=$(aws cloudformation describe-stacks \
        --stack-name "$STACK_NAME" \
        --region "$REGION" \
        --query "Stacks[0].Outputs[?OutputKey=='ImageRefreshProjectName'].OutputValue | [0]" \
        --output text); then
        echo "❌ Error: Could not read the outputs of stack $STACK_NAME in region $REGION"
        exit 1
    fi

    if [ -z "$PROJECT_NAME" ] || [ "$PROJECT_NAME" = "None" ]; then
        echo "❌ Error: Stack $STACK_NAME has no ImageRefreshProjectName output."
        echo "Set 'scheduled_image_refresh = manual' (or 'weekly') in config.ini and redeploy the solution first."
        exit 1
    fi
    echo "✅ Image refresh project: $PROJECT_NAME"
}

# Function to start the image refresh build
start_build() {
    echo "🚀 Starting image refresh of stack $STACK_NAME..."

    local build_info
    if ! build_info=$(aws codebuild start-build \
        --project-name "$PROJECT_NAME" \
        --region "$REGION" \
        --query "build.[id, arn]" \
        --output text); then
        echo "❌ Error: Could not start the image refresh build (an image refresh may already be running)"
        exit 1
    fi

    read -r BUILD_ID BUILD_ARN <<< "$build_info"
    local account_id
    account_id=$(echo "$BUILD_ARN" | cut -d ':' -f 5)
    # The build id has the format <project-name>:<uuid>; the console URL needs the colon encoded
    BUILD_URL="https://${REGION}.console.aws.amazon.com/codesuite/codebuild/${account_id}/projects/${PROJECT_NAME}/build/${BUILD_ID//:/%3A}/?region=${REGION}"

    echo "✅ Image refresh started"
    echo "Build ID: $BUILD_ID"
    echo "Console:  $BUILD_URL"
}

# Function to wait until the build finishes
wait_for_build() {
    echo "⏳ Waiting for the image refresh to finish (checking every ${POLL_INTERVAL_SECONDS} seconds)..."

    local status_info build_status build_phase last_phase=""
    while true; do
        if ! status_info=$(aws codebuild batch-get-builds \
            --ids "$BUILD_ID" \
            --region "$REGION" \
            --query "builds[0].[buildStatus, currentPhase]" \
            --output text); then
            echo "❌ Error: Could not read the status of build $BUILD_ID"
            exit 1
        fi
        read -r build_status build_phase <<< "$status_info"

        if [ "$build_phase" != "$last_phase" ]; then
            echo "$(date -u +%H:%M:%S) UTC - status: $build_status, phase: $build_phase"
            last_phase=$build_phase
        fi

        case "$build_status" in
            "IN_PROGRESS")
                sleep "$POLL_INTERVAL_SECONDS"
                ;;
            "SUCCEEDED")
                echo -e "\n✅ Image refresh completed successfully!"
                return 0
                ;;
            *)
                echo -e "\n❌ Image refresh finished with status $build_status. See the build logs: $BUILD_URL"
                exit 1
                ;;
        esac
    done
}

# Main execution
main() {
    check_prerequisites
    get_project_name
    start_build

    if [ "$WAIT_FOR_BUILD" = true ]; then
        wait_for_build
    else
        echo -e "\n📝 The refresh rebuilds the container images and redeploys the stack."
        echo "Run with -w to wait for it to finish, or follow it with the console link above."
    fi
}

# Run main function
main
