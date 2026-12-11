import csv
import json
import numpy as np
import math
import os
import io
from contextlib import contextmanager


class ClassroomScorer:
    """课堂评分器类，用于计算课堂教学质量评估分数"""

    def __init__(self, weight_data=None, csv_files=None):
        """初始化课堂评分器

        Args:
            weight_data: 权重数据，可以是：
                        1. 字典格式的权重数据（直接使用）
                        2. 文件路径字符串（从文件读取）
                        3. None（使用默认文件路径）
            csv_files: CSV文件字典，支持两种value类型：
                      1. io.StringIO对象（优先级更高）
                      2. 文件路径字符串
                      格式: {
                          '师生行为': io.StringIO对象 或 'path/to/师生行为.csv',
                          '话语形式': io.StringIO对象 或 'path/to/话语形式.csv',
                          '话语功能': io.StringIO对象 或 'path/to/话语功能.csv',
                          '师生情绪': io.StringIO对象 或 'path/to/师生情绪.csv'
                      }
        """

        # 处理权重数据
        if isinstance(weight_data, str):
            # 使用传入的文件路径
            self.weight_data = None
            self.weight_file_path = weight_data
        elif isinstance(weight_data, dict):
            # 直接使用传入的权重字典
            self.weight_data = weight_data
            self.weight_file_path = None
        elif weight_data is None:
            # 使用默认文件路径
            self.weight_data = None
            self.weight_file_path = r'bsd\result\weight\local_weight_vectors_20250801_115218.json'
        else:
            raise TypeError("weight_data参数必须是字典、字符串路径或None")

        # 设置CSV文件路径
        if csv_files is None:
            # 默认路径
            self.csv_files = {
                '话语形式': None,
                '话语功能': None,
                '师生情绪': None
            }
        elif isinstance(csv_files, dict):
            self.csv_files = csv_files
        else:
            raise TypeError("csv_files参数必须是字典类型")

        # 预设权重数据
        self._local_weights = None

        # 缓存数据，避免重复读取
        self._classroom_data = None

    def _validate_csv_files(self):
        """验证CSV文件是否存在（仅对文件路径进行验证）"""
        missing_files = []
        for name, file_source in self.csv_files.items():
            # 如果是字符串路径，检查文件是否存在
            if isinstance(file_source, str) and not os.path.exists(file_source):
                missing_files.append(f"{name}: {file_source}")

        if missing_files:
            raise FileNotFoundError(f"以下CSV文件不存在: {missing_files}")

    @contextmanager
    def _read_csv_source(self, source):
        """读取CSV数据源，支持io.StringIO和文件路径"""
        if isinstance(source, io.StringIO):
            # 重置StringIO的位置到开头
            source.seek(0)
            yield csv.DictReader(source)
        elif isinstance(source, str):
            # 文件路径
            with open(source, 'r', encoding='utf-8-sig') as file_obj:
                yield csv.DictReader(file_obj)
        else:
            raise TypeError(f"不支持的CSV数据源类型: {type(source)}")

    def _load_classroom_data(self):
        """从三个CSV数据源中读取课堂数据，返回字典格式的三个部分数据"""
        if self._classroom_data is not None:
            return self._classroom_data

        # 验证文件存在性（仅对文件路径）
        self._validate_csv_files()

        # 初始化三个部分的数据字典
        classroom_data = {
            '关键能力': {'test_vector': [], 'quality_vector': []},  # 原话语功能
            '关键行为': {'test_vector': [], 'quality_vector': []},  # 原话语形式
            '情感体验': {'test_vector': [], 'quality_vector': []}  # 原师生情绪
        }

        try:
            # 1. 处理话语形式数据 -> 关键行为
            form_source = self.csv_files['话语形式']
            with self._read_csv_source(form_source) as reader:
                for row in reader:
                    if row.get('维度') != '维度':  # 跳过标题行
                        first_level = row.get('一级指标', '').strip()
                        if first_level:  # 确保一级指标不为空
                            # 读取占比和优质课数据
                            ratio_str = row.get('汇总', '').strip()
                            quality_str = row.get('优质课', '').strip()

                            if ratio_str and quality_str:
                                if ratio_str.endswith('%') and quality_str.endswith('%'):
                                    try:
                                        ratio_value = float(ratio_str[:-1])
                                        quality_value = float(quality_str[:-1])
                                        classroom_data['关键行为']['test_vector'].append(ratio_value)
                                        classroom_data['关键行为']['quality_vector'].append(quality_value)
                                    except ValueError as e:
                                        print(f"警告：话语形式数据格式错误 - {ratio_str}, {quality_str}: {e}")

            # 2. 处理话语功能数据 -> 关键能力
            function_source = self.csv_files['话语功能']
            with self._read_csv_source(function_source) as reader:
                for row in reader:
                    if row.get('维度') != '维度':  # 跳过标题行
                        first_level = row.get('一级指标', '').strip()
                        if first_level:  # 确保一级指标不为空
                            # 读取汇总和优质课数据
                            summary_str = row.get('汇总', '').strip()
                            quality_str = row.get('优质课', '').strip()

                            if summary_str and quality_str:
                                if summary_str.endswith('%') and quality_str.endswith('%'):
                                    try:
                                        summary_value = float(summary_str[:-1])
                                        quality_value = float(quality_str[:-1])
                                        classroom_data['关键能力']['test_vector'].append(summary_value)
                                        classroom_data['关键能力']['quality_vector'].append(quality_value)
                                    except ValueError as e:
                                        print(f"警告：话语功能数据格式错误 - {summary_str}, {quality_str}: {e}")

            # 3. 处理师生情绪数据 -> 情感体验
            emotion_source = self.csv_files['师生情绪']
            with self._read_csv_source(emotion_source) as reader:
                for row in reader:
                    if row.get('维度') != '维度':  # 跳过标题行
                        second_level = row.get('二级指标', '').strip()
                        if second_level:  # 确保二级指标不为空
                            # 读取占比和优质课数据
                            ratio_str = row.get('占比', '').strip()
                            quality_str = row.get('优质课', '').strip()

                            if ratio_str and quality_str:
                                if ratio_str.endswith('%') and quality_str.endswith('%'):
                                    try:
                                        ratio_value = float(ratio_str[:-1])
                                        quality_value = float(quality_str[:-1])
                                        classroom_data['情感体验']['test_vector'].append(ratio_value)
                                        classroom_data['情感体验']['quality_vector'].append(quality_value)
                                    except ValueError as e:
                                        print(f"警告：师生情绪数据格式错误 - {ratio_str}, {quality_str}: {e}")

            # 验证数据完整性
            self._validate_classroom_data(classroom_data)

            # 缓存数据
            self._classroom_data = classroom_data
            return classroom_data

        except Exception as e:
            raise RuntimeError(f"读取课堂数据时发生错误: {e}")

    def _validate_classroom_data(self, classroom_data):
        """验证课堂数据的完整性"""
        for section_name, section_data in classroom_data.items():
            test_len = len(section_data['test_vector'])
            quality_len = len(section_data['quality_vector'])

            if test_len == 0 or quality_len == 0:
                raise ValueError(f"{section_name}部分没有有效数据")

            if test_len != quality_len:
                raise ValueError(f"{section_name}部分的待测课向量和优质课向量长度不匹配: {test_len} vs {quality_len}")

    def _load_weight_data(self):
        """读取局部权重数据"""
        # 如果已经有权重数据，直接使用
        if self._local_weights is not None:
            return self._local_weights

        # 如果已经有权重数据字典，直接使用
        if self.weight_data is not None:
            local_weights = self.weight_data

            # 如果传入的是完整的权重数据结构，提取local_weight_vectors
            if 'local_weight_vectors' in local_weights:
                local_weights = local_weights['local_weight_vectors']

            # 验证权重数据完整性
            required_sections = ['关键能力', '关键行为', '情感体验']
            missing_sections = [section for section in required_sections if section not in local_weights]

            if missing_sections:
                raise KeyError(f"权重数据中缺少以下部分的权重数据: {missing_sections}")

            self._local_weights = local_weights
            return local_weights

        # 否则从文件读取
        if self.weight_file_path and os.path.exists(self.weight_file_path):
            try:
                with open(self.weight_file_path, 'r', encoding='utf-8') as file:
                    data = json.load(file)

                # 提取局部权重向量
                if 'local_weight_vectors' not in data:
                    raise KeyError("权重文件中缺少 'local_weight_vectors' 字段")

                local_weights = data['local_weight_vectors']

                # 验证权重数据完整性
                required_sections = ['关键能力', '关键行为', '情感体验']
                missing_sections = [section for section in required_sections if section not in local_weights]

                if missing_sections:
                    raise KeyError(f"权重文件中缺少以下部分的权重数据: {missing_sections}")

                self._local_weights = local_weights
                return local_weights

            except json.JSONDecodeError as e:
                print(f"警告: 权重文件格式错误，使用内置权重: {e}")
            except Exception as e:
                print(f"警告: 读取权重文件时发生错误，使用内置权重: {e}")

        # 如果以上方法都失败了，使用内置权重字典
        print("使用内置权重进行计算...")

        # 内置权重字典
        builtin_weights = {
            '关键能力': [0.2892215568862275, 0.2245508982035928, 0.274251497005988, 0.2119760479041916],
            '关键行为': [0.1550989726885492, 0.2979203207216237, 0.1881733901277875, 0.2387872713605613,
                         0.1200200451014783],
            '情感体验': [0.0790790790790791, 0.0790790790790791, 0.0790790790790791,
                         0.0954287620954288, 0.0954287620954288, 0.0954287620954288, 0.4764764764764765]
        }

        self._local_weights = builtin_weights
        return builtin_weights

    def _calculate_weighted_difference(self, test_vector, quality_vector, weights):
        """计算加权差异度：利用加权欧氏距离
        Dw = √Σi Wi⋅(ei-ti)²
        其中：ei为第i项指标的参考向量值（优质课），ti为待评估课堂的对应指标值，Wi为预设的指标权重系数
        """
        if len(test_vector) != len(quality_vector) or len(test_vector) != len(weights):
            raise ValueError(
                f"向量长度不匹配: test={len(test_vector)}, quality={len(quality_vector)}, weights={len(weights)}")

        weighted_sum = 0
        for i in range(len(test_vector)):
            # 计算差值的平方
            diff_squared = (quality_vector[i] - test_vector[i]) ** 2
            # 加权
            weighted_sum += weights[i] * diff_squared

        # 计算加权欧氏距离
        weighted_distance = math.sqrt(weighted_sum)

        return weighted_distance

    def _calculate_final_score(self, dw, dmax):
        """计算最终得分：S = 100 * (1 - Dw/dmax)
        其中：Dw为加权差异度，dmax为理论最大差异度
        """
        if dmax == 0:
            return 100  # 如果dmax为0，说明没有差异，得分为满分

        score = 100 * (1 - dw / dmax)
        # 确保得分在0-100范围内
        score = max(0, min(100, score))

        return score

    def _calculate_theoretical_max_difference(self, quality_vector, weights):
        """计算理论最大差异度dmax
        假设待测课堂向量全为0（最差情况），优质课向量为实际值
        """
        weighted_sum = 0
        for i in range(len(quality_vector)):
            # 最大差异为优质课向量值本身（假设待测课为0）
            diff_squared = quality_vector[i] ** 2
            weighted_sum += weights[i] * diff_squared

        dmax = math.sqrt(weighted_sum)
        return dmax

    def get_scores(self):
        def map_to_score(value):
            """
            将0-100之间的数值映射到70-95之间

            参数:
                value (int/float): 输入的数值，应在0-100范围内

            返回:
                float: 映射后的分数，在70-95范围内
            """
            # 确保输入值在0-100范围内（超出范围则截断）
            clamped_value = max(0.0, min(100.0, float(value)))

            # 线性映射公式：y = (x / 100) * (95 - 70) + 70
            mapped_score = (clamped_value / 100) * 25 + 50
            return mapped_score
        """计算并返回课堂评估分数列表 [关键能力, 关键行为, 情感体验]"""
        # 读取课堂数据（字典格式）
        classroom_data = self._load_classroom_data()

        # 读取局部权重数据
        local_weights = self._load_weight_data()

        scores = []

        # 计算关键能力部分得分（原话语功能）
        test_ability = classroom_data['关键能力']['test_vector']
        quality_ability = classroom_data['关键能力']['quality_vector']
        weights_ability = local_weights['关键能力']

        dw_ability = self._calculate_weighted_difference(test_ability, quality_ability, weights_ability)
        dmax_ability = self._calculate_theoretical_max_difference(quality_ability, weights_ability)
        score_ability = self._calculate_final_score(dw_ability, dmax_ability)
        scores.append(round(map_to_score(score_ability)))

        # 计算关键行为部分得分（原话语形式）
        test_behavior = classroom_data['关键行为']['test_vector']
        quality_behavior = classroom_data['关键行为']['quality_vector']
        weights_behavior = local_weights['关键行为']

        dw_behavior = self._calculate_weighted_difference(test_behavior, quality_behavior, weights_behavior)
        dmax_behavior = self._calculate_theoretical_max_difference(quality_behavior, weights_behavior)
        score_behavior = self._calculate_final_score(dw_behavior, dmax_behavior)
        scores.append(round(map_to_score(score_behavior)))

        # 计算情感体验部分得分（原师生情绪）
        test_emotion = classroom_data['情感体验']['test_vector']
        quality_emotion = classroom_data['情感体验']['quality_vector']
        weights_emotion = local_weights['情感体验']

        dw_emotion = self._calculate_weighted_difference(test_emotion, quality_emotion, weights_emotion)
        dmax_emotion = self._calculate_theoretical_max_difference(quality_emotion, weights_emotion)
        score_emotion = self._calculate_final_score(dw_emotion, dmax_emotion)

        scores.append(round(map_to_score(score_emotion)))
        print("##############@@",scores)

        return scores

    def get_detailed_report(self):
        """获取详细的评分报告"""
        # 读取课堂数据
        classroom_data = self._load_classroom_data()
        local_weights = self._load_weight_data()

        # 获取分数
        scores = self.get_scores()
        score_ability, score_behavior, score_emotion = scores

        # 构建向后兼容的向量格式
        all_test_vector = (classroom_data['关键能力']['test_vector'] +
                           classroom_data['关键行为']['test_vector'] +
                           classroom_data['情感体验']['test_vector'])
        all_quality_vector = (classroom_data['关键能力']['quality_vector'] +
                              classroom_data['关键行为']['quality_vector'] +
                              classroom_data['情感体验']['quality_vector'])

        report = {
            '总体信息': {
                '待测课向量': all_test_vector,
                '优质课向量': all_quality_vector
            },
            '关键能力': {
                '待测课向量': classroom_data['关键能力']['test_vector'],
                '优质课向量': classroom_data['关键能力']['quality_vector'],
                '权重向量': local_weights['关键能力'],
                '得分': round(score_ability, 2)
            },
            '关键行为': {
                '待测课向量': classroom_data['关键行为']['test_vector'],
                '优质课向量': classroom_data['关键行为']['quality_vector'],
                '权重向量': local_weights['关键行为'],
                '得分': round(score_behavior, 2)
            },
            '情感体验': {
                '待测课向量': classroom_data['情感体验']['test_vector'],
                '优质课向量': classroom_data['情感体验']['quality_vector'],
                '权重向量': local_weights['情感体验'],
                '得分': round(score_emotion, 2)
            },
            '总结': {
                '关键能力得分': round(score_ability, 2),
                '关键行为得分': round(score_behavior, 2),
                '情感体验得分': round(score_emotion, 2)
            }
        }

        return report

    def print_detailed_report(self):
        """打印详细的评分报告"""
        # def map_to_score(value):
        #     """
        #     将0-100之间的数值映射到70-95之间
        #
        #     参数:
        #         value (int/float): 输入的数值，应在0-100范围内
        #
        #     返回:
        #         float: 映射后的分数，在70-95范围内
        #     """
        #     # 确保输入值在0-100范围内（超出范围则截断）
        #     clamped_value = max(0.0, min(100.0, float(value)))
        #
        #     # 线性映射公式：y = (x / 100) * (95 - 70) + 70
        #     mapped_score = (clamped_value / 100) * 25 + 70
        #     return mapped_score
        try:
            report = self.get_detailed_report()

            print(f"待测课向量 T = {report['总体信息']['待测课向量']}")
            print(f"优质课向量 Q = {report['总体信息']['优质课向量']}")

            print("\n=== 关键能力部分 ===")
            print(f"待测课向量: {report['关键能力']['待测课向量']}")
            print(f"优质课向量: {report['关键能力']['优质课向量']}")
            print(f"权重向量: {report['关键能力']['权重向量']}")
            print(f"关键能力得分: {report['关键能力']['得分']}")

            print("\n=== 关键行为部分 ===")
            print(f"待测课向量: {report['关键行为']['待测课向量']}")
            print(f"优质课向量: {report['关键行为']['优质课向量']}")
            print(f"权重向量: {report['关键行为']['权重向量']}")
            print(f"关键行为得分: {report['关键行为']['得分']}")

            print("\n=== 情感体验部分 ===")
            print(f"待测课向量: {report['情感体验']['待测课向量']}")
            print(f"优质课向量: {report['情感体验']['优质课向量']}")
            print(f"权重向量: {report['情感体验']['权重向量']}")
            print(f"情感体验得分: {report['情感体验']['得分']}")

            print("\n=== 总结 ===")
            a = {
                '关键能力得分': report['总结']['关键能力得分'],
                '关键行为得分': report['总结']['关键行为得分'],
                '情感体验得分': report['总结']['情感体验得分'],
                '课堂综合评分': int(round((report['总结']['关键能力得分'] + report['总结']['关键行为得分'] + report['总结'][
                    '情感体验得分']) / 3)),
            }
            return a

        except Exception as e:
            print(f"生成报告时发生错误: {e}")


if __name__ == "__main__":
    # csv_files = {
    #     '话语形式': r".\doc\话语形式.csv",
    #     '话语功能': r".\doc\话语功能.csv",
    #     '师生情绪': r".\doc\师生情绪1.csv"
    # }

    csv_files = {
        '话语形式': r"D:\pycharm\project_bsd\pythonProject4\话语形式分析结果\话语形式_总结_20251104170139.csv",
        '话语功能': r"D:\pycharm\project_bsd\pythonProject4\话语功能分析结果\话语功能_分类结果汇总_20251104170139.csv",
        '师生情绪': r"D:\pycharm\project_bsd\pythonProject4\师生情绪与行为\20251104170139_师生情绪.csv"
    }
    # csv_files = {
    #     '话语形式': r"D:\pycharm\project_bsd\pythonProject4\modules\bsd\doc\话语形式.csv",
    #     '话语功能': r"D:\pycharm\project_bsd\pythonProject4\modules\bsd\doc\话语功能.csv",
    #     '师生情绪': r"D:\pycharm\project_bsd\pythonProject4\modules\bsd\doc\师生情绪1.csv"
    # }

    # 使用默认权重
    try:
        # 创建评分器实例
        scorer = ClassroomScorer(csv_files=csv_files)

        # 打印详细报告
        a = scorer.print_detailed_report()
        print(a)

    except Exception as e:
        print(f"程序执行错误: {e}")

    # # 使用外部权重
    # weight_data = r'.\result\weight\local_weight_vectors_20250801_115218.json'
    # try:
    #     # 创建评分器实例
    #     scorer = ClassroomScorer(csv_files=csv_files,weight_data=weight_data)
    #
    #     # 打印详细报告
    #     a = scorer.print_detailed_report()
    #     print(a)
    #
    # except Exception as e:
    #     print(f"程序执行错误: {e}")



