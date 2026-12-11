import openai
import json
import csv
import os
from typing import Dict, List, Tuple
import re


class ProblemImprovement:
    def __init__(self, api_key=None, csv_files=None, weight_file_path=None):
        self.api = api_key
        self.client = openai.OpenAI(
            api_key=self.api,
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1")
        self.indicators = {
            '师生行为': ['全班讲解', '个别指导', '教师巡视', '学生听讲', '学生回答', '学生做题', '小组活动',
                         '汇报展示'],
            '关键能力': ['知识理解', '表达交流', '实践应用', '创造迁移'],
            '关键行为': ['陈述', '提问', '回答', '反馈', '管理'],
            '情感体验': ['积极', '中性', '消极', '积极', '中性', '消极', '积极']
        }
        self.weight_file_path = weight_file_path
        self.csv_files = csv_files

    def read_csv_data(self, file_path: str, column_name: str) -> List[str]:
        """读取CSV文件并返回指定列的数据列表"""
        data = []
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                # 跳过可能的BOM字符
                content = file.read()
                content = content.lstrip('\ufeff')

                # 重新解析CSV
                reader = csv.reader(content.splitlines())
                headers = next(reader)  # 读取表头

                # 查找目标列的索引
                try:
                    column_index = headers.index(column_name)
                except ValueError:
                    # 如果找不到指定列名，尝试查找相似的列
                    for i, header in enumerate(headers):
                        if column_name in header:
                            column_index = i
                            break
                    else:
                        raise ValueError(f"在文件 {file_path} 中找不到列: {column_name}")

                # 读取数据
                for row in reader:
                    if len(row) > column_index and row[column_index].strip():
                        # 处理百分比格式
                        value = row[column_index].strip().rstrip('%')
                        try:
                            # 尝试转换为浮点数
                            float_value = float(value)
                            data.append(float_value)
                        except ValueError:
                            # 如果无法转换为数字，保留原始值
                            data.append(value)

        except Exception as e:
            raise Exception(f"读取CSV文件 {file_path} 时出错: {str(e)}")
        return data

    def extract_teacher_student_data(self, file_path: str) -> Dict[str, List[float]]:
        """提取师生行为数据"""
        result = {'test': [], 'quality': []}
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                content = file.read()
                content = content.lstrip('\ufeff')
                reader = csv.reader(content.splitlines())
                headers = next(reader)

                # 查找占比和优质课列的索引
                ratio_index = -1
                quality_index = -1
                for i, header in enumerate(headers):
                    if '占比' in header:
                        ratio_index = i
                    elif '优质课' in header:
                        quality_index = i

                if ratio_index == -1 or quality_index == -1:
                    raise ValueError("找不到占比或优质课列")

                # 读取二级指标数据
                for row in reader:
                    if len(row) > max(ratio_index, quality_index) and row[1] == '二级指标':
                        try:
                            test_value = float(row[ratio_index].strip().rstrip('%'))
                            quality_value = float(row[quality_index].strip().rstrip('%'))
                            result['test'].append(test_value / 100)  # 转换为小数
                            result['quality'].append(quality_value / 100)  # 转换为小数
                        except (ValueError, IndexError):
                            continue

        except Exception as e:
            raise Exception(f"提取师生行为数据时出错: {str(e)}")
        return result

    def extract_discourse_data(self, file_path: str, is_form: bool = False) -> Dict[str, List[float]]:
        """提取话语形式或话语功能数据"""
        result = {'test': [], 'quality': []}
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                content = file.read()
                content = content.lstrip('\ufeff')
                reader = csv.reader(content.splitlines())
                headers = next(reader)

                # 查找占比和优质课列的索引
                ratio_index = -1
                quality_index = -1
                for i, header in enumerate(headers):
                    if '占比' in header and '汇总' not in header:
                        ratio_index = i
                    elif '优质课' in header:
                        quality_index = i

                if ratio_index == -1 or quality_index == -1:
                    raise ValueError("找不到占比或优质课列")

                # 读取一级指标数据
                current_indicator = None
                for row in reader:
                    if len(row) > 1 and row[1] and not row[2]:  # 一级指标行
                        current_indicator = row[1]
                        try:
                            test_value = float(row[ratio_index].strip().rstrip('%'))
                            quality_value = float(row[quality_index].strip().rstrip('%'))
                            result['test'].append(test_value / 100)  # 转换为小数
                            result['quality'].append(quality_value / 100)  # 转换为小数
                        except (ValueError, IndexError):
                            continue

        except Exception as e:
            raise Exception(f"提取话语数据时出错: {str(e)}")
        return result

    def extract_emotion_data(self, file_path: str) -> Dict[str, List[float]]:
        """提取情感体验数据"""
        result = {'test': [], 'quality': []}
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                content = file.read()
                content = content.lstrip('\ufeff')
                reader = csv.reader(content.splitlines())
                headers = next(reader)

                # 查找占比和优质课列的索引
                ratio_index = -1
                quality_index = -1
                for i, header in enumerate(headers):
                    if '占比' in header:
                        ratio_index = i
                    elif '优质课' in header:
                        quality_index = i

                if ratio_index == -1 or quality_index == -1:
                    raise ValueError("找不到占比或优质课列")

                # 读取教师情绪和学生情绪数据
                teacher_emotions = []
                student_emotions = []
                student_attention = []

                for row in reader:
                    if len(row) > max(ratio_index, quality_index):
                        if row[1] == '教师情绪' and row[2] in ['积极', '中性', '消极']:
                            try:
                                test_value = float(row[ratio_index].strip().rstrip('%'))
                                quality_value = float(row[quality_index].strip().rstrip('%'))
                                teacher_emotions.append((test_value / 100, quality_value / 100))
                            except (ValueError, IndexError):
                                continue
                        elif row[1] == '学生情绪' and row[2] in ['积极', '中性', '消极']:
                            try:
                                test_value = float(row[ratio_index].strip().rstrip('%'))
                                quality_value = float(row[quality_index].strip().rstrip('%'))
                                student_emotions.append((test_value / 100, quality_value / 100))
                            except (ValueError, IndexError):
                                continue
                        elif row[1] == '学生注意力' and row[2] == '积极':
                            try:
                                test_value = float(row[ratio_index].strip().rstrip('%'))
                                quality_value = float(row[quality_index].strip().rstrip('%'))
                                student_attention.append((test_value / 100, quality_value / 100))
                            except (ValueError, IndexError):
                                continue

                # 按照情感体验的顺序组合数据
                for test, quality in teacher_emotions:
                    result['test'].append(test)
                    result['quality'].append(quality)

                for test, quality in student_emotions:
                    result['test'].append(test)
                    result['quality'].append(quality)

                for test, quality in student_attention:
                    result['test'].append(test)
                    result['quality'].append(quality)

        except Exception as e:
            raise Exception(f"提取情感体验数据时出错: {str(e)}")
        return result

    def get_dict(self) -> tuple:
        """从四个CSV文件读取课堂评估数据，返回待测课和优质课的指标占比字典"""
        try:
            # 初始化向量字典
            test_vectors = {}
            quality_vectors = {}

            # 处理师生行为数据
            if '师生行为' in self.csv_files and os.path.exists(self.csv_files['师生行为']):
                behavior_data = self.extract_teacher_student_data(self.csv_files['师生行为'])
                test_vectors['师生行为'] = behavior_data['test']
                quality_vectors['师生行为'] = behavior_data['quality']

            # 处理话语功能数据（对应关键能力）
            if '话语功能' in self.csv_files and os.path.exists(self.csv_files['话语功能']):
                discourse_function_data = self.extract_discourse_data(self.csv_files['话语功能'])
                test_vectors['关键能力'] = discourse_function_data['test']
                quality_vectors['关键能力'] = discourse_function_data['quality']

            # 处理话语形式数据（对应关键行为）
            if '话语形式' in self.csv_files and os.path.exists(self.csv_files['话语形式']):
                discourse_form_data = self.extract_discourse_data(self.csv_files['话语形式'], is_form=True)
                test_vectors['关键行为'] = discourse_form_data['test']
                quality_vectors['关键行为'] = discourse_form_data['quality']

            # 处理师生情绪数据（对应情感体验）
            if '师生情绪' in self.csv_files and os.path.exists(self.csv_files['师生情绪']):
                emotion_data = self.extract_emotion_data(self.csv_files['师生情绪'])
                test_vectors['情感体验'] = emotion_data['test']
                quality_vectors['情感体验'] = emotion_data['quality']

            # 构建待测课字典和优质课字典（指标：占比）
            test_dict = {}
            quality_dict = {}

            # 按照indicators的顺序处理数据
            for dimension, indicators_list in self.indicators.items():
                if dimension in test_vectors:
                    test_values = test_vectors[dimension]
                    # 确保指标数量与向量长度匹配
                    for i, indicator in enumerate(indicators_list):
                        if i < len(test_values):
                            test_dict[indicator] = test_values[i]

                if dimension in quality_vectors:
                    quality_values = quality_vectors[dimension]
                    # 确保指标数量与向量长度匹配
                    for i, indicator in enumerate(indicators_list):
                        if i < len(quality_values):
                            quality_dict[indicator] = quality_values[i]

            # 返回元组：(待测课字典, 优质课字典)
            return test_dict, quality_dict

        except FileNotFoundError as e:
            raise FileNotFoundError(f"找不到必要的数据文件: {str(e)}")
        except Exception as e:
            raise Exception(f"读取数据时出错: {str(e)}")

    def get_problem_analysis(self) -> str:
        """获取问题分析部分"""
        test_dict, quality_dict = self.get_dict()

        prompt = f"""
# 任务
你的核心任务是通过对比待测课和优质课的指标占比，对课堂教学中存在的主要问题和不足进行分析。

# 输出要求
通过对比待测课和优质课的指标占比，分析课堂教学中存在的主要问题和不足。具体为："数据表明，本节课各项指标表现...，但在...仍有一定的改进空间。例如，...环节虽...，但...，该环节...占比低于优质课，...。在...层面，虽然...，但...，...，特别是...有待加强。...环节主要是...，...类话语较少，表现为...，缺乏...。此外，..."

# 关键要求
- 背景要求: 必须先对比待测课和优质课的指标占比，了解该课堂中老师采用的教学方式，以及学生的学习情况。知晓待测课在不同方面与优质课的差距。
- 结构要求: 必须以制表符(\t)或4个空格开头实现首行缩进。内容的格式遵从每个要素中"具体为："后面的内容。
- 内容要求: 必须生成一个内容完整连贯的段落，不准分段。
- 格式要求: 严禁使用任何形式的列表（如 1, 2, 3）、分点符号（•）或JSON格式。 输出内容除了这段文字外，不应包含任何标题、解释、前言或任何其他额外标记。
- 段落要求： 最多只允许输出内容只有一个换行符，不允许有两个及以上。

#输出示例：
\t数据表明,本节课各项指标表现已贴近优质课的水平,但在关键教学环节仍有一定的改进空间。例如,课堂导入环节教师虽能有效创设情境,但学生思维启动过程稍显局促,该环节个人表达类的话语占比低于优质课,更多依赖教师单向引导,未能充分展现学生从生活经验到数学概念的自主建构过程。在活动实施层面,虽设计多元探究任务,但部分活动未能有效激发全体学生的认知投入,特别是基础薄弱学生的思维卷入度有待加强。课堂总结环节主要是对知识点的归纳总结,比较归纳、迁移创新、情感态度类话语较少,表现为对知识体系的整合力度不足,缺乏对概率概念与生活决策、统计方法之间的结构化关联阐释。此外,信息技术工具的应用尚停留在基础演示功能,未能充分发挥数字技术对认知难点突破和思维可视化的支持作用。

# 下面是你需要对比的待测课和优质课指标占比：
待测课指标占比: {test_dict}
优质课指标占比: {quality_dict}
"""

        try:
            response = self.client.chat.completions.create(
                model="deepseek-v3",
                messages=[
                    {
                        "role": "system",
                        "content": "你是一个擅长对课堂进行问题分析的分析助手。"
                    },
                    {
                        "role": "user",
                        "content": f"{prompt}"
                    }
                ],
                max_tokens=1500,
                temperature=0.5
            )

            response = response.choices[0].message.content.strip()
            result = {
                "status": "success",
                "problem_analysis": response,
            }

            return result

        except Exception as e:
            # 返回错误信息的JSON格式
            error_result = {
                "status": "error",
                "error_message": str(e),
            }
            return error_result

    def get_improvement_suggestions(self) -> str:
        """获取改进建议部分"""
        test_dict, quality_dict = self.get_dict()
        problem_analysis_result = self.get_problem_analysis()
        problem_analysis = problem_analysis_result.get("problem_analysis", "") if isinstance(problem_analysis_result,
                                                                                             dict) else problem_analysis_result

        prompt = f"""
# 任务
你的核心任务是通过对比待测课和优质课的指标占比，针对课堂教学的问题分析结果提出具体的改进策略和实施方案。

# 输出要求
针对发现的问题提出具体的改进策略和实施方案。

# 关键要求
- 背景要求: 必须先对比待测课和优质课的指标占比，读取问题分析来了解该课堂中存在的问题。
- 内容要求: 都是小标题+具体改进建议的形式。严禁使用除了（一）（二）等中文序号外的其他列表形式、分点符号或JSON格式。
- 输出内容除了改进建议外，不应包含任何额外的标题、解释、前言或其他标记。
- 段落要求： 最多只允许输出内容出现一个换行，不允许出现两个及以上的换行符，一定要注意。

#输出示例：
(一)情境导入环节的思维激活优化：
    教师在足球点球情境的引入上已成功激发学生兴趣,可进一步激活学生的思维水平,触及概率比较的本质。例如构建三级问题链深化思考:第一级抛出对比情境"球员A过去10次进7球,球员B过去5次进3球,优先选派谁?",利用磁贴投票暴露学生"仅比较绝对值"的思维惯性;第二级制造认知冲突"若A参赛100次进70球,B参赛50次进30球,谁更稳定?",引导学生发现比率比较的价值;第三级抽象转化"如何用数学工具量化可能性?",借助动态决策天平教具,左侧放置历史进球数卡片,右侧生成概率数值,实现生活问题向数学概念的思维过渡。
(二)核心概念建构的认知冲突设计：
    公式生成环节教师引导学生发现概率计算方法,建议进一步加强对"等可能性"前提的认知建构。例如增设非常规骰子对比实验:提供3D打印的重心偏移骰子,让学生分组收集50次投掷数据,与标准骰子实验对比。当学生发现偏移骰子出现6点的频率高达28%时(理论值16.7%),引导其自主总结"等可能性"对古典概型的重要性。利用双屏互动装置,左屏呈现理论计算过程,右屏动态绘制实验频率折线图,用红色标注偏差超过10%的数据点,强化视觉认知冲击。
(三)迁移应用的真实情境重构：
    概率计算练习已完成基础目标,建议增加真实决策场景的迁移训练。例如将情境改造为校园歌手大赛晋级方案设计给定甲班28人、乙班24人、丙班20人的报名数据,要求设计"公平且利于本校选手"的抽签规则。通过角色扮演(组委会代表、参赛学生、家长监督员)展开三方辩论,在"概率计算(如甲班晋级概率=28/72)""实际公平性""操作可行性"的多维博弈中,理解概率的工具性与局限性。利用AR沙盘实时生成不同方案的概率分布云图,直观呈现决策影响。
(四)技术工具的认知深化应用：
    现有技术使用多停留在数据展示层面,建议发挥深层认知建构作用。例如开发智能概率模拟器,设置两大核心功能:一是"实验参数调节器",允许学生滑动调整实验次数(10-10000次)、骰子偏心度等变量,同步生成概率分布玫瑰图;二是"认知误区捕捉器",当出现"10次实验得3次6点就断言概率30%"等错误时,自动触发对比模块一一左侧回放该组实验片段,右侧叠加大数据模拟的100 万次实验频率收敛动画,通过视觉反差揭示"小样本误差"本质。

# 下面是你需要对比的待测课和优质课指标占比以及问题分析结果：
待测课指标占比: {test_dict}
优质课指标占比: {quality_dict}
问题分析结果: {problem_analysis}
"""

        try:
            response = self.client.chat.completions.create(
                model="deepseek-v3",
                messages=[
                    {
                        "role": "system",
                        "content": "你是一个擅长提供课堂改进建议的分析助手。"
                    },
                    {
                        "role": "user",
                        "content": f"{prompt}"
                    }
                ],
                max_tokens=1500,
                temperature=0.5
            )

            response = response.choices[0].message.content.strip()
            response = re.sub(r'\n\s*\n', '\n', response)  # 移除多个连续换行
            response = re.sub(r'^[\\t ]+', '', response, flags=re.MULTILINE)

            result = {
                "status": "success",
                "improvement_suggestions": response,
            }

            return result

        except Exception as e:
            # 返回错误信息的JSON格式
            error_result = {
                "status": "error",
                "error_message": str(e),
            }
            return error_result


if __name__ == "__main__":
    # 设置你的OpenAI API密钥
    API_KEY = os.environ.get("DASHSCOPE_API_KEY", "")  # 请替换为你的实际API密钥
    csv_files = {
        '师生行为': r".\doc\师生行为.csv",
        '话语形式': r".\doc\话语形式.csv",
        '话语功能': r".\doc\话语功能.csv",
        '师生情绪': r".\doc\师生情绪.csv"
    }

    weight_file_path = r'.\result\weight\local_weight_vectors_20250801_115218.json'

    # 创建总结器实例
    problem_improvement = ProblemImprovement(api_key=API_KEY, csv_files=csv_files, weight_file_path=weight_file_path)

    try:
        # 处理口水稿文件
        problem_analysis = problem_improvement.get_problem_analysis()["problem_analysis"]
        improvement_suggestions = problem_improvement.get_improvement_suggestions()["improvement_suggestions"]
        print("问题分析：", problem_analysis)
        print("改进建议：", improvement_suggestions)
    except Exception as e:
        print(f"处理失败: {str(e)}")