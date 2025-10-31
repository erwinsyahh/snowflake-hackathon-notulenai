import snowflake.snowpark as snowpark
import snowflake.snowpark.functions as F
from snowflake.snowpark.functions import col
from llm import main, generate_html_email_body
# from assets.code_stage.llm.llm import main, generate_html_email_body            # For Debugging
from collections import defaultdict
import json
import os
import docx


def log_status(session: snowpark.Session, file_path: str, status: str, error_msg: str = None):
    log_df = session.create_dataframe(
        [[file_path, status, error_msg]],
        schema=["FILE_PATH", "STATUS", "ERROR_MESSAGE"]
    )
    log_table = session.table("PROCESSING_LOG")
    log_table.merge(
        log_df,
        (log_table['FILE_PATH'] == log_df['FILE_PATH']),
        [
            snowpark.functions.when_matched().update({"STATUS": log_df['STATUS'], "ERROR_MESSAGE": log_df['ERROR_MESSAGE'], "LAST_PROCESSED_TIMESTAMP": snowpark.functions.current_timestamp()}),
            snowpark.functions.when_not_matched().insert({"FILE_PATH": log_df['FILE_PATH'], "STATUS": log_df['STATUS'], "ERROR_MESSAGE": log_df['ERROR_MESSAGE']})
        ]
    )

# --- Main procedure logic ---
def run(session: snowpark.Session) -> str:
    db = "SNOWFLAKE_INTELLIGENCE"
    schema = "AGENTS"
    raw_transcripts_table = f"{db}.{schema}.RAW_TRANSCRIPTS"
    log_table_name = f"{db}.{schema}.PROCESSING_LOG"
    meetings_table_name = f"{db}.{schema}.MEETINGS"
    participants_table_name = f"{db}.{schema}.MEETING_PARTICIPANTS"
    action_items_table_name = f"{db}.{schema}.ACTION_ITEMS"
    attachments_table_name = f"{db}.{schema}.MEETING_ATTACHMENTS"
    users_table_name = f"{db}.{schema}.USERS"
    stage_name = f"@{db}.{schema}.MEETINGS_STAGE"
    
    email_tool_proc = f"{db}.{schema}.SEND_EMAIL"

    # Get internal users data
    internal_users_df = session.table(users_table_name).filter(col("IS_INTERNAL") == True)
    internal_users_set = set(row['FULL_NAME'] for row in internal_users_df.select("FULL_NAME").collect())
    
    # User Lookup
    users_df = session.table(users_table_name).select("FULL_NAME", "USER_ID", "EMAIL")
    user_lookup = {row['FULL_NAME']: (row['USER_ID'], row['EMAIL']) for row in users_df.collect()}    
    
    # File Discovery
    all_files_in_stage = [f["name"] for f in session.sql(f"LIST {stage_name}").collect()]

    meeting_packages = defaultdict(list)
    for file_path in all_files_in_stage:
        directory_path = os.path.dirname(file_path)
        if not directory_path:
            continue
        meeting_packages[directory_path].append(os.path.basename(file_path))

    log_table = session.table(log_table_name)
    processed_dirs_df = log_table.filter(F.col("STATUS") == 'SUCCESS')
    processed_dirs_set = set(row['FILE_PATH'] for row in processed_dirs_df.select("FILE_PATH").collect())
    dirs_to_process = [d for d in meeting_packages.keys() if d not in processed_dirs_set]

    if not dirs_to_process:
        return "No new meeting packages to process."

    processed_count = 0
    TEMP_DIR = "/tmp"

    for dir_path in dirs_to_process:
        try:
            files_in_package = meeting_packages[dir_path]
            main_transcript_file = None
            attachments = []

            # Find the main transcript vs attachments
            for file_name in files_in_package:
                ext = os.path.splitext(file_name)[1].lower()
                if ext in ['.docx', '.json', '.txt'] and not main_transcript_file:
                    main_transcript_file = file_name
                else:
                    attachments.append(file_name)

            if not main_transcript_file:
                raise ValueError(f"No main transcript file (.docx, .json, .txt) found in directory: {dir_path}")
                
            transcript_stage_path = '@' + os.path.join(dir_path, main_transcript_file)
            print(transcript_stage_path)
                
            session.file.get(transcript_stage_path, TEMP_DIR)
            local_file_path = os.path.join(TEMP_DIR, main_transcript_file)
            local_file_name = os.path.basename(file_path)

            _, file_extension = os.path.splitext(main_transcript_file)
            file_extension = file_extension.lower()

            if file_extension == '.json':
                with open(local_file_path, 'r', encoding='utf-8') as f:
                    raw_json = json.load(f)
                    full_text = raw_json.get("full_text", "")

            elif file_extension == '.docx':
                doc = docx.Document(local_file_path)
                full_text = "\n".join([para.text for para in doc.paragraphs])
                
            elif file_extension == '.txt':
                with open(local_file_path, 'r', encoding='utf-8') as f:
                    full_text = f.read()

            else:
                raise ValueError(f"Unsupported file type: '{file_extension}' for file: {local_file_name}")

            # Call LLM for Extractions
            md, data = main(session, file_path=local_file_path)
            
            # Archive Raw Transcript
            transcript_df = session.create_dataframe([[transcript_stage_path, full_text, md]], schema=["FILE_PATH", "RAW_TRANSCRIPT", "AI_SUMMARY"])
            transcript_df.write.mode("append").save_as_table(raw_transcripts_table, column_order='name')

            # MEETINGS table
            meeting_name = data.get("meeting_title", "Untitled Meeting")
            meeting_dt = data.get("meeting_date_time")
            exec_summary = data.get("summary", "")
            
            # Create a source DataFrame for the merge
            meetings_df = session.create_dataframe(
                [[meeting_name, meeting_dt, exec_summary, transcript_stage_path]],
                schema=["MEETING_NAME", "MEETING_DATE_TIME", "SUMMARY", "RAW_FILE_PATH"]
            )
            meetings_df.write.mode("append").save_as_table(meetings_table_name, column_order='name')
            
            # meeting_id = session.table(meetings_table_name).filter(col("RAW_FILE_PATH") == transcript_stage_path).select("MEETING_ID").collect()[0][0]
            meeting_id_result = session.sql(f"SELECT MAX(MEETING_ID) FROM {meetings_table_name}").collect()
            if not meeting_id_result:
                raise ValueError("Failed to retrieve MEETING_ID after insert. The meetings table might be empty or inaccessible.")
            meeting_id = meeting_id_result[0][0]
            
            # PARTICIPANTS & ACTION ITEMS
            participants = data.get("participants", [])
            if participants:
                participant_data_to_insert = []
                for name in participants:
                    user_id, email = user_lookup.get(name, (None, None))
                    if not user_id:
                        new_user_id = 'EXT_' + name.upper().replace(' ', '_').replace('.', '')
                        session.sql(
                            f"INSERT INTO {users_table_name} (USER_ID, FULL_NAME, IS_INTERNAL) VALUES (?, ?, FALSE)",
                            params=[new_user_id, name]
                        ).collect()
                        
                        user_id = new_user_id
                        user_lookup[name] = user_id, '-'  # No email for external users
                    participant_data_to_insert.append([meeting_id, user_id])

                if participant_data_to_insert:
                    participants_df = session.create_dataframe(
                        participant_data_to_insert, 
                        schema=["MEETING_ID", "USER_ID"]
                    )
                    participants_df.write.mode("append").save_as_table(participants_table_name, column_order='name')

            # Lookup internal users for action item filter
            action_items = data.get("tasks", [])
            if action_items:
                filtered_action_items_data = []
                for item in action_items:
                    assigned_to = item.get('assigned_to')
                    if isinstance(assigned_to, str) and assigned_to:
                        individual_assignees = [name.strip() for name in assigned_to.split(',')]
                        for assignee in individual_assignees:
                            if assignee in internal_users_set:
                                assignee_user_id, _ = user_lookup.get(assignee, (None, None))
                                if assignee_user_id:
                                    filtered_action_items_data.append([
                                        meeting_id, 
                                        item.get('task_description'), 
                                        assignee_user_id,
                                        item.get('due_date_iso'),
                                        item.get('due_date_original')
                                    ])
                if filtered_action_items_data:
                    action_items_df = session.create_dataframe(
                        filtered_action_items_data, 
                        schema=["MEETING_ID", "TASK_DESCRIPTION", "ASSIGNED_TO", "DUE_DATE", "DUE_DATE_ORIGINAL"]
                    )
                    action_items_df.write.mode("append").save_as_table(action_items_table_name, column_order='name')
            
            if attachments:
                attachment_data = []
                for attachment_filename in attachments:
                    _ , file_type = os.path.splitext(attachment_filename)
                    attachment_stage_path = f"@{dir_path}/{attachment_filename}" # Construct full path
                    print(attachment_stage_path)
                    attachment_data.append([
                        meeting_id,
                        attachment_stage_path, 
                        attachment_filename,
                        file_type.lower().strip('.') 
                    ])
                    
                attachment_df = session.create_dataframe(
                    attachment_data, 
                    schema=["MEETING_ID", "ATTACHMENT_FILE_PATH", "FILE_NAME", "FILE_TYPE"]
                )
                attachment_df.write.mode("append").save_as_table(attachments_table_name, column_order='name')
                
            if participants:
                email_subject = f"AI Meeting Summary: {meeting_name}, {meeting_dt}"
                email_body = generate_html_email_body(meeting_name, meeting_dt, md)
                print(email_body)
                for name in participants:
                    if name in internal_users_set:
                        user_id, recipient_email = user_lookup.get(name, (None, None))
                        if recipient_email: # Check if email exists
                            session.sql(
                                f"CALL {email_tool_proc}(?, ?, ?)",
                                params=[recipient_email, email_subject, email_body]
                            ).collect()
                                                    
            log_status(session, dir_path, 'SUCCESS')
            processed_count += 1
        except Exception as e:
            error_message = str(e).replace("'", "''")
            print(error_message)
            log_status(session, dir_path, 'FAILED', error_message)

    session.call('update_chunks_table') # Called to update chunk table for indexing

    return f"Processed {processed_count} files out of {len(dirs_to_process)} candidates."