import snowflake.snowpark as snowpark
import json

def run(session: snowpark.Session, meeting_id: int) -> dict:
    """Get presigned URLs for attachments of a given meeting ID."""
    # The SQL query, using '?' for parameter binding
    
    meetings_stage_name = "@MEETINGS_STAGE"

    sql_query = f"""
    SELECT
        FILE_NAME,
        GET_PRESIGNED_URL({meetings_stage_name},
                SUBSTRING(ATTACHMENT_FILE_PATH, CHARINDEX('/', ATTACHMENT_FILE_PATH) + 1)
            ) AS PRESIGNED_URL
    FROM
        MEETING_ATTACHMENTS
    WHERE
        MEETING_ID = {meeting_id}
    """
    results_df = session.sql(sql_query).collect()
    results = [row.as_dict() for row in results_df]
    return results