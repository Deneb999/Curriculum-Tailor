import shutil

import json
import os
import subprocess
from jinja2 import Environment, FileSystemLoader
from groq import Groq
from dotenv import load_dotenv

from data.config import ASSISTANT_PROMPT, OUTPUT_DIR, MODEL, SUMMARIZE_MESSAGE, CV_MESSAGE


def escape_latex(s):
    if not isinstance(s, str):
        return s
    escape_chars = {
        '&': r'\&', '%': r'\%', '$': r'\$', '#': r'\#', '_': r'\_',
        '{': r'\{', '}': r'\}', '~': r'\textasciitilde{}', '^': r'\textasciicircum{}'
    }
    return "".join(escape_chars.get(c, c) for c in s)


def escape_dict(data):
    if isinstance(data, dict):
        return {k: escape_dict(v) for k, v in data.items()}
    elif isinstance(data, list):
        return [escape_dict(v) for v in data]
    elif isinstance(data, str):
        return escape_latex(data)
    else:
        return data

def create_output_folder(folder_path):

    if os.path.exists(folder_path):
        print(f"Deleting contents from {folder_path}")
        for filename in os.listdir(folder_path):
            file_path = os.path.join(folder_path, filename)
            try:
                if os.path.isfile(file_path) or os.path.islink(file_path):
                    os.unlink(file_path)  # Delete files or symlinks
                elif os.path.isdir(file_path):
                    shutil.rmtree(file_path)  # Delete sub-folders
            except Exception as e:
                print(f'Failed to delete {file_path}. Reason: {e}')
    else:
        print(f"Created {folder_path}")
        os.makedirs(folder_path)

load_dotenv("data/.env")
def prompt_assistant(messages, json_mode=False):
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        print("\n[!] WARNING: GROQ_API_KEY environment variable not found.")
        exit()
    else:
        client = Groq(api_key=api_key)
        args = {"model":MODEL, "messages":messages, "temperature":0.2, "max_tokens":4000}
        if json_mode:
            args["response_format"] = {"type": "json_object"}
        response = client.chat.completions.create(**args)

        return response.choices[0].message.content


def main():
    create_output_folder(OUTPUT_DIR)
    print("Loading master resume and job description...")
    with open('data/master_resume.json', 'r') as f:
        master_resume = json.load(f)
    with open('data/job_description.txt', 'r') as f:
        job_description = f.read()

    print(f"Sending to LLM ({MODEL}) for summary...")
    message_chain = [{"role": "system", "content": ASSISTANT_PROMPT},
                {"role": "user", "content": "My complete Master Resume: "+json.dumps(master_resume)},
                {"role": "user", "content": "Job description: "+job_description},
                {"role": "user", "content":SUMMARIZE_MESSAGE}]
    summary = prompt_assistant(messages=message_chain)
    with open("output/summary.txt", "w") as f:
        f.write(summary)
    message_chain.append({"role":"assistant", "content":summary})

    print("Creating JSON CV...")
    message_chain.append({"role":"user", "content":CV_MESSAGE})
    cv_json = prompt_assistant(messages=message_chain, json_mode=True)
    tailored_data = json.loads(cv_json)
    with open("output/cv.json", "w") as f:
        json.dump(tailored_data, f, indent=4)

    print("Escaping LaTeX characters...")
    safe_data = escape_dict(tailored_data)

    print("Rendering LaTeX template...")
    # Custom Jinja tags to prevent conflicts with LaTeX brackets {}
    env = Environment(
        block_start_string='<%',
        block_end_string='%>',
        variable_start_string='<<',
        variable_end_string='>>',
        comment_start_string='<#',
        comment_end_string='#>',
        trim_blocks=True,
        autoescape=False,
        loader=FileSystemLoader('.')
    )

    template = env.get_template('template/template.tex')
    rendered_tex = template.render(**safe_data)
    tex_filename = 'tailored_resume.tex'
    tex_path = os.path.join(OUTPUT_DIR, tex_filename)

    with open(tex_path, 'w') as f:
        f.write(rendered_tex)

    print("Compiling PDF...")
    try:
        subprocess.run(['pdflatex', '-interaction=nonstopmode', f'-output-directory={OUTPUT_DIR}',
                        'tailored_resume.tex'], check=True,
                       stdout=subprocess.DEVNULL)
        print("\n>>> [SUCCESS] tailored_resume.pdf generated. <<<")
    except FileNotFoundError:
        print("\n[Error] 'pdflatex' not found on your system.")
        print("Please install a LaTeX distribution (TeX Live for Linux/Mac, MiKTeX for Windows).")
    except subprocess.CalledProcessError:
        print("\n[Error] pdflatex compilation failed. Check the 'tailored_resume.log' file for syntax errors.")


if __name__ == "__main__":
    main()