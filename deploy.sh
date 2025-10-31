#!/bin/bash
# Run with ./deploy_files.sh

# This script uploads the necessary project files to their respective Snowflake stages.
# Connection configuration is assumed to be set up in connections.toml under the 'hackathon_trial' context.

echo "--- 🚀 Starting Snowflake Environment Setup ---"

# 1. Set the Snowflake context to the desired database and schema
echo "Running initial setup SQL script..."
snow sql -f sql/01_initial_setup.sql -c hackathon_trial
echo "--- ✅ Database and schema setup complete ---"

# 2. Upload all files from 'assets/code_stage/' to the 'CODE_STAGE' stage
echo "Uploading files to the 'CODE_STAGE' stage..."
snow sql -q "PUT file://assets/code_stage/llm/* @CODE_STAGE/llm AUTO_COMPRESS = FALSE" -c hackathon_trial
snow sql -q "PUT file://assets/code_stage/procedures/* @CODE_STAGE/procedures AUTO_COMPRESS = FALSE" -c hackathon_trial
snow sql -q "PUT file://assets/code_stage/cortex/* @CODE_STAGE/cortex AUTO_COMPRESS = FALSE" -c hackathon_trial
snow sql -q "PUT file://assets/code_stage/tools/* @CODE_STAGE/tools AUTO_COMPRESS = FALSE" -c hackathon_trial

# 3. Upload all files from 'assets/meetings_stage/' to the 'MEETINGS_STAGE' stage
echo "Uploading files to the 'MEETINGS_STAGE' stage..."
snow sql -q "PUT file://assets/meetings_stage/EXT_TTI_101025/* @MEETINGS_STAGE/EXT_TTI_101025 AUTO_COMPRESS = FALSE" -c hackathon_trial
snow sql -q "PUT file://assets/meetings_stage/INT_ITCR_231025/* @MEETINGS_STAGE/INT_ITCR_231025 AUTO_COMPRESS = FALSE" -c hackathon_trial
snow sql -q "PUT file://assets/meetings_stage/INT_MFR_241025/* @MEETINGS_STAGE/INT_MFR_241025 AUTO_COMPRESS = FALSE" -c hackathon_trial
snow sql -q "PUT file://assets/meetings_stage/INT_PIW_221025/* @MEETINGS_STAGE/INT_PIW_221025 AUTO_COMPRESS = FALSE" -c hackathon_trial
echo "--- ✅ Assets uploaded ---"

# 4. Configure row-level security policies
echo "Setting up row-level security policies..."
snow sql -f sql/02_setup_access.sql -c hackathon_trial
echo "--- ✅ Row-level security policies configured ---"

# 5. Deploy stored procedure and call to populate initial data 
echo "Deploying stored procedures and populating initial data..."
snow sql -f sql/03_deploy_procedures_tools.sql -c hackathon_trial
echo "--- ✅ Stored procedures deployed and initial data populated ---"

echo "--- ✅ Environment setup steps completed successfully! ---"

