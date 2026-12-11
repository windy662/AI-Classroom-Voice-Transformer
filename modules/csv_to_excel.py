import pandas as pd
import os


def csv_to_excel(csv_file_path):
    """
    将CSV文件转换为Excel文件

    参数:
        csv_file_path: CSV文件的路径

    返回:
        str: 转换后的Excel文件路径
    """
    # 检查输入文件是否存在
    if not os.path.exists(csv_file_path):
        raise FileNotFoundError(f"CSV文件不存在: {csv_file_path}")

    # 检查输入文件是否为CSV格式
    if not csv_file_path.endswith('.csv'):
        raise ValueError(f"输入文件不是CSV格式: {csv_file_path}")

    # 生成输出Excel文件路径（替换扩展名）
    excel_file_path = os.path.splitext(csv_file_path)[0] + '.xlsx'

    try:
        # 读取CSV文件，尝试自动检测编码
        df = pd.read_csv(csv_file_path, sep=',', encoding_errors='replace')

        # 将数据写入Excel文件
        df.to_excel(excel_file_path, index=False, engine='openpyxl')
        print(f"转换成功: {csv_file_path} -> {excel_file_path}")

        # 返回Excel文件路径
        return excel_file_path
    except Exception as e:
        print(f"转换失败: {str(e)}")
        raise


# 使用示例
if __name__ == "__main__":
    # 输入CSV文件路径
    input_csv = "input.csv"

    try:
        # 转换并获取Excel文件路径
        excel_path = csv_to_excel(input_csv)
        print(f"Excel文件已保存至: {excel_path}")
    except Exception as e:
        print(f"操作失败: {e}")
