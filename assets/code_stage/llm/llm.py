from datetime import datetime
import json
from snowflake import cortex
from snowflake.snowpark import Session
from snowflake.snowpark import functions as F
from docx import Document
import markdown
from templates import INPUT_PROMPT, HTML_EMAIL_TEMPLATE
# from assets.code_stage.llm.templates import INPUT_PROMPT, HTML_EMAIL_TEMPLATE          # For Debugging

def get_token_count(
    session: Session,
    llm_input: str,
    llm_output: str,
    model_name: str = "snowflake-arctic",
) -> tuple[int, int]:
    query = """
        SELECT SNOWFLAKE.CORTEX.COUNT_TOKENS(?,?) AS TOKEN_COUNTS
    """
    input_token_count = session.sql(
        query=query, params=[model_name, llm_input]
    ).collect()[0]["TOKEN_COUNTS"]
    output_token_count = session.sql(
        query=query, params=[model_name, llm_output]
    ).collect()[0]["TOKEN_COUNTS"]
    return input_token_count, output_token_count

def build_input_prompt(
    template: str,    
    file_path: str,
    input_transcript: str,
) -> str:
    """Format the final prompt for LLM."""
    return template.format(
        file_name = file_path,
        input_transcript = input_transcript
    )

def extract_text_from_docx(file_path):
   doc = Document(file_path)
   full_text = []
   for para in doc.paragraphs:
       full_text.append(para.text)
   return '\n'.join(full_text)

def generate_html_email_body(meeting_name,
                             meeting_dt,
                             md) -> str:
    md_as_html = markdown.markdown(md, extensions=['tables'])
    email_body = HTML_EMAIL_TEMPLATE.format(
        meeting_name= meeting_name,
        meeting_dt= meeting_dt,
        md_as_html= md_as_html
    )
    return email_body

def main(session, model_name='claude-4-sonnet', file_path='assets/meetings_stage/EXT_TTI_101025/transcript.docx'):
    template = INPUT_PROMPT
    prompt = build_input_prompt(template=template,
                                file_path=file_path,
                                input_transcript=extract_text_from_docx(file_path)
                                )
    output = cortex.Complete(model_name, prompt)
    input_token_count, output_token_count = get_token_count(session, llm_input=prompt, llm_output=output)
    print(f"Input and Output Token Counts: {input_token_count}, {output_token_count}")
    print(output)

    parts = output.split("---JSON OUTPUT---")
    markdown_summary = parts[0].strip()
    json_string = parts[1].strip()
    data = json.loads(json_string)

    return markdown_summary, data