import csv
import json
import re
from datetime import datetime
from typing import Dict, List, Optional


class DialogueAnalyzer:
    """对话分析器：一级/二级指标同级展示，编号严格匹配需求"""

    # 一级指标（4类）及对应编号
    PRIMARY_TYPE_MAPPING = {
        "知识理解": 16,
        "表达交流": 17,
        "实践应用": 18,
        "创造迁移": 19
    }

    # 二级指标（11类）及对应编号
    SECONDARY_TYPE_MAPPING = {
        "观察记忆": 20,
        "概括理解": 21,
        "说明论证": 22,
        "经历经验": 23,
        "主观看法": 24,
        "情感态度": 25,
        "分析计算": 26,
        "推测解释": 27,
        "简单问题解决": 28,
        "综合问题解决": 29,
        "猜想探究": 30,
        "发现创新": 31  # 补充完整11类（用户列出11项，编号到31）
    }

    def __init__(self):
        self.csv_data: List[Dict] = []  # CSV内容+时间
        self.txt_data: List[Dict] = []  # TXT内容+一/二级指标
        self.result: Dict = {}
        self.metadata = {
            "generated_at": datetime.now().isoformat(),
            "primary_type_mapping": self.PRIMARY_TYPE_MAPPING,  # 一级指标映射
            "secondary_type_mapping": self.SECONDARY_TYPE_MAPPING  # 二级指标映射
        }

    def clean_content(self, content: str) -> str:
        """轻量清洗内容，保留核心文字"""
        if not isinstance(content, str):
            return ""
        content = content.strip()
        content = re.sub(r'[\x00-\x1F\x7F]', '', content)  # 去除不可见字符
        content = re.sub(r'\s+', ' ', content)  # 合并连续空格
        return content

    def parse_txt_line(self, line: str, line_num: int) -> Optional[Dict]:
        """解析TXT行，严格校验一级/二级指标有效性"""
        line = line.strip()
        if not line:
            print(f"TXT第{line_num}行：空行，跳过")
            return None

        # 按|分割为：内容 | 一级指标 | 二级指标
        parts = [p.strip() for p in re.split(r'\s*\|\s*', line, maxsplit=2)]
        if len(parts) < 3:
            print(f"TXT第{line_num}行：格式错误（需3部分），原始行：{line[:50]}...")
            return None

        content_part, primary, secondary = parts[0], parts[1], parts[2]
        # 提取纯内容（移除角色前缀，如"老师："）
        pure_content = re.sub(r'^[^:：]+[:：]\s*', '', content_part).strip()
        if not pure_content:
            print(f"TXT第{line_num}行：内容为空，跳过")
            return None

        # 严格校验一级指标（必须在指定4类中）
        if primary not in self.PRIMARY_TYPE_MAPPING:
            print(f"TXT第{line_num}行：无效一级指标「{primary}」，支持的一级指标：{list(self.PRIMARY_TYPE_MAPPING.keys())}")
            return None

        # 严格校验二级指标（必须在指定11类中）
        if secondary not in self.SECONDARY_TYPE_MAPPING:
            print(f"TXT第{line_num}行：无效二级指标「{secondary}」，支持的二级指标：{list(self.SECONDARY_TYPE_MAPPING.keys())}")
            return None

        return {
            "raw_content": pure_content,
            "cleaned_content": self.clean_content(pure_content),
            "primary": primary,  # 一级指标名称
            "secondary": secondary,  # 二级指标名称
            "line_num": line_num
        }

    def read_csv(self, csv_path: str) -> "DialogueAnalyzer":
        """读取CSV，提取时间和内容（保持稳定）"""
        required_cols = {"时间", "内容"}
        header_map = {}

        try:
            # 检测分隔符
            with open(csv_path, "r", encoding="utf-8") as f:
                sample = f.read(2048)
            delimiter = max({',': sample.count(','), '\t': sample.count('\t'), ';': sample.count(';')},
                           key=lambda k: sample.count(k))
            print(f"CSV分隔符：{repr(delimiter)}")

            with open(csv_path, "r", encoding="utf-8") as f:
                reader = csv.reader(f, delimiter=delimiter)
                headers = [h.strip() for h in next(reader, [])]  # 表头
                if not headers:
                    raise ValueError("CSV无表头")

                # 映射表头（支持模糊匹配）
                for col in headers:
                    for target in required_cols:
                        if target in col or col in target:
                            header_map[col] = target
                            break

                # 解析内容行
                row_num = 2
                for row in reader:
                    try:
                        row_dict = {headers[i].strip(): row[i].strip() for i in range(min(len(headers), len(row)))}

                        # 提取内容
                        content_col = next((k for k, v in header_map.items() if v == "内容"), None)
                        if not content_col or content_col not in row_dict:
                            print(f"CSV第{row_num}行：无'内容'列，跳过")
                            row_num += 1
                            continue
                        content = row_dict[content_col]
                        cleaned_content = self.clean_content(content)
                        if not cleaned_content:
                            print(f"CSV第{row_num}行：内容为空，跳过")
                            row_num += 1
                            continue

                        # 解析时间（支持分:秒、时:分:秒、纯秒数）
                        time_col = next((k for k, v in header_map.items() if v == "时间"), None)
                        if not time_col or time_col not in row_dict:
                            print(f"CSV第{row_num}行：无'时间'列，跳过")
                            row_num += 1
                            continue
                        time_str = row_dict[time_col]
                        if not time_str:
                            print(f"CSV第{row_num}行：时间为空，跳过")
                            row_num += 1
                            continue

                        try:
                            parts = list(map(int, time_str.split(':')))
                            if len(parts) == 2:
                                time_seconds = parts[0] * 60 + parts[1]
                            elif len(parts) == 3:
                                time_seconds = parts[0] * 3600 + parts[1] * 60 + parts[2]
                            else:
                                time_seconds = int(time_str)
                        except (ValueError, TypeError):
                            print(f"CSV第{row_num}行：时间格式错误（{time_str}），跳过")
                            row_num += 1
                            continue

                        self.csv_data.append({
                            "time_seconds": float(time_seconds),
                            "cleaned_content": cleaned_content,
                            "row_num": row_num
                        })

                    except Exception as e:
                        print(f"CSV第{row_num}行：处理失败（{e}），跳过")
                    row_num += 1

            if not self.csv_data:
                raise ValueError("CSV无有效内容行")
            print(f"CSV读取完成，共{len(self.csv_data)}条有效记录")
            return self
        except Exception as e:
            raise RuntimeError(f"读取CSV失败：{e}")

    def read_txt(self, txt_path: str) -> "DialogueAnalyzer":
        """读取TXT，解析一级/二级指标（严格校验）"""
        try:
            with open(txt_path, "r", encoding="utf-8") as f:
                lines = [line.strip() for line in f.readlines() if line.strip()]

            for line_num, line in enumerate(lines, start=1):
                parsed = self.parse_txt_line(line, line_num)
                if parsed:
                    self.txt_data.append(parsed)

            if not self.txt_data:
                raise ValueError("TXT无有效条目")
            print(f"TXT读取完成，共{len(self.txt_data)}条有效条目")
            return self
        except Exception as e:
            raise RuntimeError(f"读取TXT失败：{e}")

    def match_and_generate(self) -> "DialogueAnalyzer":
        """核心：一级/二级同级生成，编号严格对应需求"""
        if not self.csv_data or not self.txt_data:
            raise RuntimeError("请先读取CSV和TXT")

        all_indicators: List[Dict] = []  # 一级和二级指标同级列表
        unmatched_txt = 0

        for txt_item in self.txt_data:
            txt_cleaned = txt_item["cleaned_content"]
            primary_name = txt_item["primary"]
            secondary_name = txt_item["secondary"]
            txt_line = txt_item["line_num"]
            matched = False

            # 匹配CSV内容，获取时间序列
            for csv_idx, csv_item in enumerate(self.csv_data):
                if txt_cleaned in csv_item["cleaned_content"]:
                    # 计算时间序列（一级和二级共享同一时间）
                    start_time = csv_item["time_seconds"]
                    end_time = (max(start_time + 0.1, self.csv_data[csv_idx + 1]["time_seconds"])
                               if csv_idx < len(self.csv_data) - 1
                               else start_time + 5.0)
                    duration = end_time - start_time

                    # 1. 生成一级指标条目（编号16-19）
                    all_indicators.append({
                        "indicator_type": "primary",
                        "name": primary_name,
                        "type": self.PRIMARY_TYPE_MAPPING[primary_name],  # 一级编号（16-19）
                        "startTime": round(start_time, 1),
                        "endTime": round(end_time, 1),
                        "duration": round(duration, 1),
                        "matched_csv_row": csv_item["row_num"],
                        "source_txt_line": txt_line
                    })

                    # 2. 生成二级指标条目（编号20-31）
                    all_indicators.append({
                        "indicator_type": "secondary",
                        "name": secondary_name,
                        "type": self.SECONDARY_TYPE_MAPPING[secondary_name],  # 二级编号（20-31）
                        "startTime": round(start_time, 1),
                        "endTime": round(end_time, 1),
                        "duration": round(duration, 1),
                        "matched_csv_row": csv_item["row_num"],
                        "source_txt_line": txt_line
                    })

                    print(f"TXT第{txt_line}行匹配成功：一级「{primary_name}({self.PRIMARY_TYPE_MAPPING[primary_name]})」、二级「{secondary_name}({self.SECONDARY_TYPE_MAPPING[secondary_name]})」")
                    matched = True
                    break

            if not matched:
                unmatched_txt += 1
                print(f"TXT第{txt_line}行匹配失败：一级「{primary_name}」、二级「{secondary_name}」")

        # 统计信息
        total_txt = len(self.txt_data)
        matched_txt = total_txt - unmatched_txt
        total_indicators = len(all_indicators)
        primary_count = sum(1 for item in all_indicators if item["indicator_type"] == "primary")
        secondary_count = total_indicators - primary_count

        # 匹配的CSV行去重统计
        matched_csv_rows = set(item["matched_csv_row"] for item in all_indicators)
        matched_csv = len(matched_csv_rows)
        total_csv = len(self.csv_data)

        self.result = {
            "data": self.metadata,
            "speak_form": all_indicators,  # 一级和二级同级列表
            "statistics": {
                "total_indicators": total_indicators,
                "primary_indicators_count": primary_count,
                "secondary_indicators_count": secondary_count,
                "txt_matching_rate": round(matched_txt / total_txt * 100, 1) if total_txt else 0,
                "csv_matching_rate": round(matched_csv / total_csv * 100, 1) if total_csv else 0
            }
        }
        a = self.result
        print(f"\n匹配完成：共生成{total_indicators}个指标（一级{primary_count}个，二级{secondary_count}个）")
        return self

    def to_json(self, indent=2) -> str:
        if not self.result:
            raise RuntimeError("请先执行匹配")
        return json.dumps(self.result, ensure_ascii=False, indent=indent)


if __name__ == "__main__":
    try:
        analyzer = DialogueAnalyzer()
        # 替换为实际文件路径
        analyzer.read_csv(r"D:\pycharm\project_bsd\pythonProject4\csv_results\20251023135017_result.csv") \
                .read_txt(r"D:\pycharm\project_bsd\pythonProject4\话语功能分析结果\分类后文本_20251023135017.txt") \
                .match_and_generate()

        print("\n生成的JSON结果：")
        print(analyzer.to_json())
    except Exception as e:
        print(f"执行失败：{e}")


