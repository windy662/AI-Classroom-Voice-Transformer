import pandas as pd
import os


def excel_column_to_txt(excel_file_path, column_identifier, output_filename=None):
    """
    从Excel文件中提取特定列，保存为TXT文件（每行对应Excel的一行）

    参数:
        excel_file_path (str): 输入Excel文件的完整路径（.xlsx或.xls格式）
        column_identifier (int或str): 列标识符（可以是列索引，如0表示第一列；或列名，如"内容"）
        output_filename (str, 可选): 输出TXT文件名（不含扩展名），若为None则使用Excel文件名前缀

    返回:
        str: 处理完成的TXT文件完整路径
    """
    # 验证输入Excel文件是否存在
    if not os.path.exists(excel_file_path):
        raise FileNotFoundError(f"输入文件不存在：{excel_file_path}")

    # 验证文件格式
    if not excel_file_path.endswith(('.xlsx', '.xls')):
        raise ValueError(f"不支持的文件格式，请提供Excel文件（.xlsx或.xls）")

    # 读取Excel文件
    try:
        df = pd.read_excel(excel_file_path, engine='openpyxl')
    except Exception as e:
        raise RuntimeError(f"读取Excel文件失败：{str(e)}")

    # 确定要提取的列
    try:
        if isinstance(column_identifier, int):
            # 按列索引提取（注意pandas索引从0开始）
            column_data = df.iloc[:, column_identifier]
        elif isinstance(column_identifier, str):
            # 按列名提取
            if column_identifier not in df.columns:
                raise ValueError(f"Excel中不存在列名：{column_identifier}")
            column_data = df[column_identifier]
        else:
            raise TypeError("column_identifier必须是整数（列索引）或字符串（列名）")
    except Exception as e:
        raise RuntimeError(f"提取列失败：{str(e)}")

    # 生成输出文件名和路径
    if output_filename is None:
        # 若未指定输出文件名，使用Excel文件名前缀
        excel_basename = os.path.splitext(os.path.basename(excel_file_path))[0]
        output_filename = excel_basename
    txt_file_path = os.path.join(os.path.dirname(excel_file_path), f"{output_filename}.txt")

    # 将列数据写入TXT文件（每行对应一条数据）
    try:
        with open(txt_file_path, 'w', encoding='utf-8') as f:
            for value in column_data:
                # 处理空值（转为空字符串）
                line = str(value) if pd.notna(value) else ''
                f.write(line + '\n')
    except Exception as e:
        raise RuntimeError(f"写入TXT文件失败：{str(e)}")

    return txt_file_path


# 使用示例
if __name__ == "__main__":
    # 示例1：按列索引提取（0表示第一列）
    try:
        excel_path = "示例数据.xlsx"  # 替换为你的Excel文件路径
        txt_path = excel_column_to_txt(
            excel_file_path=excel_path,
            column_identifier=0,  # 提取第一列
            output_filename="提取结果_按索引"  # 输出文件名（可选）
        )
        print(f"处理完成，TXT文件路径：{txt_path}")
    except Exception as e:
        print(f"示例1失败：{e}")

    # 示例2：按列名提取（假设Excel中有"内容"列）
    try:
        excel_path = "示例数据.xlsx"  # 替换为你的Excel文件路径
        txt_path = excel_column_to_txt(
            excel_file_path=excel_path,
            column_identifier="内容",  # 按列名提取
            output_filename="提取结果_按列名"  # 输出文件名（可选）
        )
        print(f"处理完成，TXT文件路径：{txt_path}")
    except Exception as e:
        print(f"示例2失败：{e}")