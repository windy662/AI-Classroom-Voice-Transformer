import csv
import json
import re
from datetime import datetime
from typing import Dict, List, Optional, Any


class DialogueAnalyzer:
    """对话分析器：处理对话数据和分类数据，生成时间序列分析结果"""

    # 允许的分类列表（按优先级排序：原有5个+新增10个）
    ALLOWED_CLASSIFICATIONS = [
        "管理", "陈述", "提问", "回答", "反馈",  # 原有5个指标
        "面向群体", "面向个体", "群体回答", "个体回答", "复述",  # 新增1-5
        "深化", "拓展", "评价", "发布指令", "学习指引"  # 新增6-10
    ]

    # 分类到数字的映射（原有5个+新增10个，序号连续）
    CLASSIFY_TYPE_MAPPING = {
        "陈述": 1,
        "提问": 2,
        "回答": 3,
        "反馈": 4,
        "管理": 5,
        "面向群体": 6,
        "面向个体": 7,
        "群体回答": 8,
        "个体回答": 9,
        "复述": 10,
        "深化": 11,
        "拓展": 12,
        "评价": 13,
        "发布指令": 14,
        "学习指引": 15
    }

    def __init__(self):
        self.dialogue_data: List[Dict] = []  # 存储对话数据
        self.classify_map: Dict[str, List[str]] = {}  # 内容到【分类列表】的映射（关键修改）
        self.result: Dict[str, Any] = {}  # 分析结果

    def clean_header(self, header: str) -> str:
        """清洗表头，去除隐藏字符和空格"""
        if not header:
            return ""
        header = header.strip()
        header = re.sub(r'[\x00-\x1F\x7F]', '', header)  # 去除不可见字符
        header = header.replace('　', ' ')  # 全角空格转半角
        return re.sub(r'\s+', ' ', header)  # 合并空格

    def detect_delimiter(self, file_path: str) -> str:
        """自动检测文件分隔符"""
        with open(file_path, "r", encoding="utf-8") as f:
            sample = f.read(2048)

        # 优先检查逗号和制表符
        delimiters = {
            ',': sample.count(','),
            '\t': sample.count('\t'),
            ';': sample.count(';')
        }
        return max(delimiters, key=delimiters.get)

    def clean_content(self, content: str) -> str:
        """清洗文本内容，提高匹配率"""
        if not isinstance(content, str):
            return ""
        content = content.strip()
        content = content.replace("，", ",").replace("。", ".").replace("：", ":")
        return re.sub(r"\s+", " ", content)

    def clean_classification_part(self, part: str) -> str:
        """清洗分类部分的特殊字符"""
        # 替换各种可能的连字符为标准减号
        part = part.replace('－', '-').replace('—', '-').replace('−', '-')
        # 去除首尾空格和特殊字符
        part = part.strip()
        # 去除可能的全角空格
        part = part.replace('　', ' ')
        return part

    def parse_single_classify_row(self, row: str) -> Dict[str, Optional[Any]]:
        """解析单列分类数据行（关键修改：返回多分类列表）"""
        # 清洗整行数据，替换特殊连字符
        row = self.clean_classification_part(row)

        # 分割角色和内容（第一个冒号为界）
        role_split = re.split(r':\s*', row, 1)  # 只分割第一个冒号
        if len(role_split) < 2:
            print(f"警告：无法解析分类行（缺少角色）：{row}")
            return {"role": None, "content": None, "classifies": []}

        role = role_split[0].strip()
        remaining = role_split[1].strip()

        # 分割内容和分类（第一个连字符为界）
        content_split = re.split(r'\s*[-－—−]\s*', remaining, 1)  # 只分割第一个连字符
        if len(content_split) < 2:
            print(f"警告：无法解析分类行（缺少分类）：{row}")
            return {"role": role, "content": self.clean_content(remaining), "classifies": []}

        content = self.clean_content(content_split[0])
        classify_part = content_split[1].strip()

        # 拆分所有分类部分（处理各种连字符）
        classify_parts = [self.clean_classification_part(p) for p in re.split(r'\s*[-－—−]\s*', classify_part)]

        # 筛选所有允许的分类（关键修改：从“取第一个”改为“取所有匹配项”）
        matched_classifies = [part for part in classify_parts if part in self.ALLOWED_CLASSIFICATIONS]

        if not matched_classifies:
            print(f"警告：分类行「{row}」中未找到有效分类（{self.ALLOWED_CLASSIFICATIONS}）")
            return {"role": role, "content": content, "classifies": []}

        return {
            "role": role,
            "content": content,
            "classifies": matched_classifies  # 返回分类列表
        }

    def read_dialogue_csv(self, csv_path: str) -> "DialogueAnalyzer":
        """读取对话CSV文件（无修改）"""
        required_cols = {"时间", "角色", "内容"}
        header_mapping = {}

        try:
            delimiter = self.detect_delimiter(csv_path)
            print(f"文件1分隔符：{repr(delimiter)}")

            with open(csv_path, "r", encoding="utf-8") as f:
                header_line = f.readline()
                if not header_line:
                    raise ValueError("文件1为空")

                raw_headers = [self.clean_header(h) for h in csv.reader([header_line], delimiter=delimiter).__next__()]

                # 建立表头映射（模糊匹配）
                for raw_header in raw_headers:
                    for target in required_cols:
                        if target in raw_header or raw_header in target:
                            header_mapping[raw_header] = target
                            break

                missing_cols = required_cols - set(header_mapping.values())
                if missing_cols:
                    raise ValueError(f"文件1缺失必需列：{missing_cols}，原始表头：{raw_headers}")

                # 读取数据行
                reader = csv.DictReader(f, fieldnames=raw_headers, delimiter=delimiter)
                for row_num, row in enumerate(reader, start=2):
                    mapped_row = {t: row[r] for r, t in header_mapping.items()}

                    content = self.clean_content(mapped_row["内容"])
                    if not content:
                        print(f"文件1第{row_num}行内容为空，跳过")
                        continue

                    # 解析时间
                    time_str = mapped_row["时间"].strip()
                    try:
                        if ':' in time_str:
                            m, s = time_str.split(':', 1)
                            time_seconds = int(m) * 60 + int(s)
                        else:
                            time_seconds = int(time_str)
                    except ValueError:
                        print(f"文件1第{row_num}行时间格式错误（{time_str}），跳过")
                        continue

                    self.dialogue_data.append({
                        "time_seconds": float(time_seconds),
                        "role": mapped_row["角色"].strip(),
                        "content": content,
                        "original_row": row_num
                    })

            if not self.dialogue_data:
                raise ValueError("文件1无有效数据")
            print(f"文件1读取成功，共{len(self.dialogue_data)}条记录")
            return self  # 支持链式调用

        except Exception as e:
            raise RuntimeError(f"读取文件1失败：{str(e)}")

    def read_classify_single_col(self, csv_path: str) -> "DialogueAnalyzer":
        """读取单列分类CSV文件（关键修改：存储分类列表）"""
        try:
            delimiter = self.detect_delimiter(csv_path)
            print(f"文件2分隔符：{repr(delimiter)}")

            with open(csv_path, "r", encoding="utf-8") as f:
                # 读取并清洗表头
                header_line = f.readline().strip()
                clean_header_name = self.clean_header(header_line)

                # 验证表头是否为"分类结果"
                if clean_header_name != "分类结果":
                    print(f"警告：文件2表头为「{clean_header_name}」，预期为「分类结果」，尝试继续解析...")

                # 读取数据行
                reader = csv.reader(f, delimiter=delimiter)
                for row_num, parts in enumerate(reader, start=2):
                    if not parts:  # 跳过空行
                        continue
                    # 单列数据取第一个元素
                    row_content = parts[0].strip()
                    if not row_content:
                        print(f"文件2第{row_num}行为空，跳过")
                        continue

                    # 解析行内容（获取多分类列表）
                    parsed = self.parse_single_classify_row(row_content)
                    if not parsed["content"] or not parsed["classifies"]:
                        continue  # 跳过解析失败的行

                    # 加入映射（内容→分类列表，关键修改）
                    if parsed["content"] in self.classify_map:
                        print(f"文件2第{row_num}行内容重复（{parsed['content']}），覆盖原分类列表为{parsed['classifies']}")
                    self.classify_map[parsed["content"]] = parsed["classifies"]

            if not self.classify_map:
                raise ValueError("文件2无有效分类数据（未找到任何允许的分类）")
            print(f"文件2读取成功，共{len(self.classify_map)}条有效内容-分类映射")
            return self  # 支持链式调用

        except Exception as e:
            raise RuntimeError(f"读取文件2失败：{str(e)}")

    def analyze(self) -> "DialogueAnalyzer":
        """执行分析，生成结果（关键修改：为每个分类生成一条时间序列）"""
        if not self.dialogue_data:
            raise RuntimeError("请先读取对话数据（调用read_dialogue_csv方法）")
        if not self.classify_map:
            raise RuntimeError("请先读取分类数据（调用read_classify_single_col方法）")

        speak_form: List[Dict] = []
        total_dialogue = len(self.dialogue_data)
        no_classify_count = 0  # 无匹配分类的对话数

        for idx, dialogue in enumerate(self.dialogue_data):
            content = dialogue["content"]
            start_time = dialogue["time_seconds"]

            # 检查是否有匹配的分类列表
            if content not in self.classify_map:
                print(f"文件1第{dialogue['original_row']}行内容（{content}）无匹配分类，跳过")
                no_classify_count += 1
                continue

            # 遍历当前内容的所有有效分类，生成多条时间序列（关键修改）
            for classify in self.classify_map[content]:
                if classify not in self.CLASSIFY_TYPE_MAPPING:
                    print(f"分类「{classify}」不在允许列表中，跳过文件1第{dialogue['original_row']}行的该分类")
                    continue
                type_num = self.CLASSIFY_TYPE_MAPPING[classify]

                # 计算结束时间（逻辑不变）
                if idx < total_dialogue - 1:
                    end_time = self.dialogue_data[idx + 1]["time_seconds"]
                    if end_time < start_time:
                        print(f"文件1第{dialogue['original_row']}行结束时间异常，默认持续5秒")
                        end_time = start_time + 5.0
                else:
                    end_time = start_time + 5.0

                # 为每个分类添加一条记录
                speak_form.append({
                    "startTime": round(start_time, 1),
                    "endTime": round(end_time, 1),
                    "type": type_num
                })

        # 结果汇总（调整统计逻辑）
        self.result = {
            "speak_form": speak_form,
            "summary": {
                "总对话数": total_dialogue,
                "有分类对话数": total_dialogue - no_classify_count,
                "无分类对话数": no_classify_count,
                "生成时间序列总数": len(speak_form),  # 因多分类，可能大于有分类对话数
                "分类映射表": self.CLASSIFY_TYPE_MAPPING
            }
        }

        print(f"\n分析完成！有分类对话数：{total_dialogue - no_classify_count}/{total_dialogue}，生成时间序列：{len(speak_form)}条")
        return self  # 支持链式调用

    def get_json_result(self, indent: int = 2) -> str:
        """获取JSON格式的分析结果（无修改）"""
        if not self.result:
            raise RuntimeError("请先执行分析（调用analyze方法）")
        return json.dumps(self.result, ensure_ascii=False, indent=indent)


# ---------------------- 使用示例 ----------------------
if __name__ == "__main__":
    try:
        # 创建分析器实例
        analyzer = DialogueAnalyzer()

        # 执行分析流程（链式调用，文件路径替换为你的实际路径）
        analyzer.read_dialogue_csv(r"D:\soft\pycharm\code\pythonProject\1_10bsd项目\1_整体接口\csv_results\20250821231456_result.csv") \
            .read_classify_single_col(r"D:\soft\pycharm\code\pythonProject\1_10bsd项目\1_整体接口\话语形式分析结果\话语形式_分类对话_20250824_224256.csv") \
            .analyze()

        # 打印结果
        print("\n生成的JSON结果：")
        print(analyzer.get_json_result())

    except Exception as e:
        print(f"\n执行失败：{str(e)}")