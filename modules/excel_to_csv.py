import pandas as pd


def excel_to_csv(excel_file_path, csv_file_path):
    # 读取Excel文件
    df = pd.read_excel(excel_file_path)

    # 将数据写入CSV文件，使用英文逗号作为分隔符
    df.to_csv(csv_file_path, index=False, sep=',', encoding='utf-8-sig')
    print("转换成功：",csv_file_path)


# 使用示例
if __name__ == "__main__":
    # 输入Excel文件路径
    input_excel = r"D:\soft\pycharm\code\pythonProject\1_10bsd项目\1_整体接口\编码结果表格.xlsx"
    # 输出CSV文件路径
    output_csv = r"D:\soft\pycharm\code\pythonProject\1_10bsd项目\1_整体接口\编码结果表格.csv"

    excel_to_csv(input_excel, output_csv)
    print(f"已将 {input_excel} 转换为 {output_csv}")
