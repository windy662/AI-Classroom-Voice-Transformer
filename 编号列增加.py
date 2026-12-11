import json


def add_serial_number_to_json(input_json_path, output_json_path):
    """
    读取JSON文件中"teach_stu_speak_content"键的数据，新增"编号"列，保存到新文件
    :param input_json_path: 输入JSON文件路径
    :param output_json_path: 输出JSON文件路径
    """
    # 1. 读取JSON文件
    try:
        with open(input_json_path, 'r', encoding='utf-8') as f:
            json_data = json.load(f)
    except FileNotFoundError:
        print(f"错误：未找到文件 {input_json_path}")
        return
    except json.JSONDecodeError:
        print(f"错误：{input_json_path} 不是有效的JSON文件")
        return

    # 2. 提取"teach_stu_speak_content"数据（检查键是否存在）
    if "teach_stu_speak_content" not in json_data:
        print("错误：JSON文件中未找到 'teach_stu_speak_content' 键")
        return

    teach_data = json_data["teach_stu_speak_content"]
    # 检查headers和rows是否存在
    if "headers" not in teach_data or "rows" not in teach_data:
        print("错误：'teach_stu_speak_content' 缺少 'headers' 或 'rows' 键")
        return

    headers = teach_data["headers"]
    rows = teach_data["rows"]

    # 3. 新增"编号"列（在表头最左侧，数据行最左侧添加序号）
    # 3.1 表头添加"编号"
    headers.insert(1, "编号")  # 在原有表头（时间、角色、内容）最前面添加"编号"

    # 3.2 数据行添加序号（从1开始递增，对应每行数据的行数）
    for idx, row in enumerate(rows, start=1):
        row.insert(1, idx)  # 在每行数据（时间、角色、内容）最前面添加编号

    # 4. 更新JSON数据并保存到新文件
    json_data["teach_stu_speak_content"] = teach_data
    with open(output_json_path, 'w', encoding='utf-8') as f:
        json.dump(json_data, f, ensure_ascii=False, indent=2)  # indent=2 保持格式美观

    print(f"处理完成！新增'编号'列后的数据已保存到 {output_json_path}")
    # 打印前5行数据示例，验证结果
    print("\n前5行数据示例（含编号）：")
    print(f"表头：{headers}")
    for i in range(min(5, len(rows))):
        print(f"第{i + 1}行：{rows[i]}")


# ------------------- 调用函数 -------------------
# 请替换为你的输入/输出JSON文件路径
INPUT_JSON_PATH = r"D:\pycharm\project_bsd\pythonProject4\整合结果\原始20250924104020_result.json"  # 原始JSON文件路径
OUTPUT_JSON_PATH = r"D:\pycharm\project_bsd\pythonProject4\整合结果\20250924104020.json"  # 新增编号后的输出文件路径

add_serial_number_to_json(INPUT_JSON_PATH, OUTPUT_JSON_PATH)