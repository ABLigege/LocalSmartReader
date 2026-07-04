# optimize_prompt.py
import json
import os

def generate_few_shot_examples(file_path="./data/bad_cases.jsonl", output_path="./data/few_shot_examples.txt"):
    """
    将人工修正后的 Bad Cases 转化为 Few-Shot 示例文本
    """
    if not os.path.exists(file_path):
        print("No bad cases found.")
        return

    examples = []
    with open(file_path, 'r', encoding='utf-8') as f:
        for line in f:
            case = json.loads(line)
            # 只有当人工补充了正确答案后才使用
            if case.get('correct_answer'):
                example = f"""
【参考示例】
用户问题：{case['question']}
标准回答：{case['correct_answer']}
"""
                examples.append(example)

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(examples))
    
    print(f"Generated {len(examples)} few-shot examples at {output_path}")
    print("请将上述内容复制到 app.py 的 QA_PROMPT_TMPL 中，以增强模型表现。")

if __name__ == "__main__":
    generate_few_shot_examples()