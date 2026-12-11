import csv
import json
from typing import List, Dict, Any


def csv_to_json(csv_file_path: str) -> List[Dict[str, Any]]:
    """
    读取CSV文件并将其转换为JSON格式（列表中的字典）

    参数:
        csv_file_path: CSV文件的路径

    返回:
        包含CSV数据的JSON格式列表，每个元素是一个字典，代表一行数据

    异常:
        FileNotFoundError: 当指定的CSV文件不存在时抛出
        Exception: 处理其他可能出现的错误
    """
    try:
        # 打开CSV文件并读取数据
        with open(csv_file_path, mode='r', encoding='utf-8') as csv_file:
            # 使用csv.DictReader读取CSV，自动将第一行作为键
            csv_reader = csv.DictReader(csv_file)

            # 将CSV数据转换为列表中的字典
            csv_data = list(csv_reader)

            return csv_data

    except FileNotFoundError:
        raise FileNotFoundError(f"指定的CSV文件不存在: {csv_file_path}")
    except Exception as e:
        raise Exception(f"处理CSV文件时发生错误: {str(e)}")


# 示例用法
if __name__ == "__main__":
    try:
        # 替换为你的CSV文件路径
        csv_path = r"C:\Users\19947\Desktop\classroom\分析结果\discourse_summary_20250731_184800.csv"
        json_data = csv_to_json(csv_path)

        # 打印转换后的JSON数据（可选）
        print(json.dumps(json_data, indent=4, ensure_ascii=False))

        # 如果需要将结果保存为JSON文件
        # with open("output.json", mode='w', encoding='utf-8') as json_file:
        #     json.dump(json_data, json_file, indent=4, ensure_ascii=False)

        print(f"成功将CSV文件转换为JSON，并保存到output.json")

    except Exception as e:
        print(f"发生错误: {str(e)}")
