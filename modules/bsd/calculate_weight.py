import json
import numpy as np
from datetime import datetime
import os

class AHPWeightCalculator:
    """AHP权重计算器"""
    
    def __init__(self,file_path=None):
        # 随机一致性指标RI表
        self.RI = {
            1: 0.00, 2: 0.00, 3: 0.52, 4: 0.89, 5: 1.12,
            6: 1.24, 7: 1.36, 8: 1.41, 9: 1.46, 10: 1.49,
            11: 1.52, 12: 1.54, 13: 1.56, 14: 1.58
        }

        # 指标体系定义
        self.indicators = {
            'A': ['师生行为', '话语形式', '话语功能', '师生情绪'],               # 维度
            'B_1': ['教师行为', '学生行为'],                                  # 一级指标，隶属于师生行为
            'B_2': ['陈述', '提问', '回答', '反馈', '管理'],                   # 一级指标，隶属于话语形式
            'B_3': ['知识理解', '表达交流', '实践应用', '创造迁移'],             # 一级指标，隶属于话语功能
            'B_4': ['教师情绪', '学生情绪'],                                  # 一级指标，隶属于师生情绪
            'C_1': ['全班讲解', '个别指导', '教师巡视'],                       # 二级指标，隶属于教师行为
            'C_2': ['学生听讲', '学生回答', '学生做题', '小组活动', '汇报展示'],  # 二级指标，隶属于学生行为
            'C_3': ['积极', '中性', '消极'],                                 # 二级指标，隶属于教师情绪
            'C_4': ['积极', '中性', '消极'],                                 # 二级指标，隶属于学生情绪
        }
        
        # 一致性阈值
        self.CR_THRESHOLD = 0.1
        self.CR_ELIMINATION_THRESHOLD = 0.3  # 严重偏离阈值

        self.file_path = file_path
    def load_data(self):
        """从JSON文件加载专家数据"""
        # 如果没有提供文件路径，使用默认路径
        # if file_path is None:
        #     file_path = r"bsd\test\ap_test\ap_test_1.json"
        #     print(f"使用默认数据文件: {file_path}")
        
        try:
            with open(self.file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return data['experts_data']
        except FileNotFoundError:
            print(f"错误：找不到文件 {self.file_path}")
            return None
        except json.JSONDecodeError:
            print(f"错误：JSON文件格式错误 {self.file_path}")
            return None
    
    def calculate_weights_geometric_mean(self, matrix):
        """使用几何平均法计算权重"""
        matrix = np.array(matrix, dtype=float)
        n = matrix.shape[0]
        
        # 步骤1：计算每行元素乘积
        row_products = np.prod(matrix, axis=1)
        
        # 步骤2：求n次方根
        weights = np.power(row_products, 1/n)
        
        # 步骤3：归一化处理
        weights = weights / np.sum(weights)
        
        return weights
    
    def consistency_check(self, matrix, weights):
        """一致性检验"""
        matrix = np.array(matrix)
        weights = np.array(weights)
        n = len(matrix)
        
        # 计算最大特征值
        weighted_sums = np.dot(matrix, weights)
        lambda_max = np.mean(weighted_sums / weights)
        
        # 计算一致性指标CI
        CI = (lambda_max - n) / (n - 1) if n > 1 else 0
        
        # 计算一致性比例CR
        RI = self.RI.get(n, 0)
        CR = CI / RI if RI > 0 else 0
        
        return {
            'lambda_max': float(lambda_max),
            'CI': float(CI),
            'CR': float(CR),
            'is_consistent': bool(CR < self.CR_THRESHOLD)
        }
    
    def find_logic_inconsistencies(self, matrix, level):
        """查找矩阵中的逻辑不一致性"""
        matrix = np.array(matrix, dtype=float)
        n = matrix.shape[0]
        inconsistencies = []
        
        # 获取指标名称
        indicator_names = self.indicators.get(level, [f"指标{i+1}" for i in range(n)])
        
        # 遍历上三角矩阵，检查传递性
        for i in range(n):
            for j in range(i+1, n):
                for k in range(j+1, n):
                    # 检查传递性：如果 a_ij 和 a_ik 已知，那么 a_jk 应该满足一定的逻辑关系
                    a_ij = matrix[i][j]  # i相对于j的重要性
                    a_ik = matrix[i][k]  # i相对于k的重要性
                    a_jk = matrix[j][k]  # j相对于k的重要性
                    
                    # 计算期望的 a_jk 范围
                    # 如果 i>j 且 i>k，那么 j和k的关系应该在合理范围内
                    if a_ij > a_ik:  # i相对于j比i相对于k更重要
                        expected_min = a_ik/a_ij
                        expected_max = 1
                    else:  # i相对于k比i相对于j更重要
                        expected_min = 1
                        expected_max = a_ik/a_ij
                    
                    # 检查是否超出合理范围
                    if a_jk < expected_min or a_jk > expected_max:
                        inconsistencies.append({
                            'position': (j, k),
                            'current_value': a_jk,
                            'indicator_j': indicator_names[j] if j < len(indicator_names) else f"指标{j+1}",
                            'indicator_k': indicator_names[k] if k < len(indicator_names) else f"指标{k+1}",
                            'expected_range': (expected_min, expected_max),
                            'reference_values': {
                                'a_ij': a_ij,
                                'a_ik': a_ik,
                                'indicator_i': indicator_names[i] if i < len(indicator_names) else f"指标{i+1}"
                            }
                        })
        
        return inconsistencies
    
    def interactive_matrix_correction(self, matrix, level, expert_name, inconsistencies):
        """交互式矩阵修正"""
        matrix = np.array(matrix, dtype=float)
        corrected_matrix = matrix.copy()
        
        print(f"\n=== 修正专家 {expert_name} 的 {level} 层级矩阵 ===")
        print(f"发现 {len(inconsistencies)} 个逻辑问题：")
        
        for idx, issue in enumerate(inconsistencies, 1):
            print(f"\n问题 {idx}:")
            print(f"位置 ({issue['indicator_j']} vs {issue['indicator_k']}) 存在逻辑问题")
            print(f"当前值: {issue['current_value']:.3f}")
            print(f"参考信息: {issue['reference_values']['indicator_i']} vs {issue['indicator_j']} = {issue['reference_values']['a_ij']:.3f}")
            print(f"参考信息: {issue['reference_values']['indicator_i']} vs {issue['indicator_k']} = {issue['reference_values']['a_ik']:.3f}")
            
            while True:
                try:
                    user_input = input(f"请输入新的值（九标度法：1-9或1/2-1/9）: ")
                    
                    # 处理分数输入
                    if '/' in user_input:
                        parts = user_input.split('/')
                        if len(parts) == 2 and parts[0].strip() == '1':
                            denominator = int(parts[1].strip())
                            if 2 <= denominator <= 9:
                                new_value = 1.0 / denominator
                            else:
                                print("分数形式只支持 1/2 到 1/9，请重新输入")
                                continue
                        else:
                            print("分数格式错误，请输入如 1/3 的形式")
                            continue
                    else:
                        # 处理整数输入
                        int_value = int(user_input)
                        if 1 <= int_value <= 9:
                            new_value = float(int_value)
                        else:
                            print("整数值必须在 1 到 9 之间，请重新输入")
                            continue
                    
                    j, k = issue['position']
                    corrected_matrix[j][k] = new_value
                    corrected_matrix[k][j] = 1/new_value  # 更新对称位置
                    print(f"已更新位置 ({j+1},{k+1}) = {new_value:.3f}, ({k+1},{j+1}) = {1/new_value:.3f}")
                    break
                    
                except ValueError:
                    print("请输入有效的数字或分数（如：3 或 1/3）")
            
            # 重新计算CR检查是否已经满足要求
            weights = self.calculate_weights_geometric_mean(corrected_matrix)
            consistency = self.consistency_check(corrected_matrix, weights)
            print(f"修正后CR = {consistency['CR']:.4f}")
            
            if consistency['CR'] < self.CR_THRESHOLD:
                print(f"✓ CR已降至 {consistency['CR']:.4f} < 0.1，修正成功！")
                return corrected_matrix.tolist(), True
        
        # 所有问题都处理完后，最终检查
        weights = self.calculate_weights_geometric_mean(corrected_matrix)
        consistency = self.consistency_check(corrected_matrix, weights)
        
        if consistency['CR'] < self.CR_THRESHOLD:
            print(f"✓ 所有逻辑问题已修正，最终CR = {consistency['CR']:.4f}")
            return corrected_matrix.tolist(), True
        else:
            print(f"⚠ 修正后CR = {consistency['CR']:.4f}，仍需进一步调整")
            # 继续查找其他逻辑问题
            remaining_issues = self.find_logic_inconsistencies(corrected_matrix, level)
            if remaining_issues:
                # 询问用户是否继续修改
                while True:
                    user_choice = input(f"发现还有 {len(remaining_issues)} 个逻辑问题，是否继续修改？(y/n): ").strip().lower()
                    if user_choice in ['y', 'yes', '是', '继续']:
                        return self.interactive_matrix_correction(corrected_matrix, level, expert_name, remaining_issues)
                    elif user_choice in ['n', 'no', '否', '不继续']:
                        print("用户选择停止修改，数据将被剔除")
                        return corrected_matrix.tolist(), False
                    else:
                        print("请输入 y(继续) 或 n(停止)")
            else:
                # 询问用户是否接受当前结果
                while True:
                    user_choice = input(f"未发现更多逻辑问题，但CR仍然偏高({consistency['CR']:.4f})，是否接受当前结果？(y/n): ").strip().lower()
                    if user_choice in ['y', 'yes', '是', '接受']:
                        print("用户选择接受当前结果")
                        return corrected_matrix.tolist(), True
                    elif user_choice in ['n', 'no', '否', '不接受']:
                        print("用户选择不接受，数据将被剔除")
                        return corrected_matrix.tolist(), False
                    else:
                        print("请输入 y(接受) 或 n(剔除)")
    
    def two_stage_data_processing(self, expert_data):
        """两阶段数据处理"""
        expert_id = expert_data['expert_id']
        expert_name = expert_data['name']
        matrices = expert_data['matrices']
        
        # print(f"\n=== 处理专家 {expert_name} 的数据 ===")
        
        processed_results = {
            'expert_id': expert_id,
            'expert_name': expert_name,
            'stage1_passed': {},  # CR < 0.1 的数据
            'stage2_corrected': {},  # 0.1 ≤ CR ≤ 0.3 修正后的数据
            'eliminated': {},  # CR > 0.3 被剔除的数据
            'final_weights': {}
        }
        
        for level, matrix_data in matrices.items():
            if not matrix_data or len(matrix_data) == 0:
                # print(f"  {level} 层级: 无数据，跳过")
                continue
            
            # 计算初始权重和一致性
            weights = self.calculate_weights_geometric_mean(matrix_data)
            consistency = self.consistency_check(matrix_data, weights)
            cr_value = consistency['CR']
            
            # print(f"  {level} 层级: CR = {cr_value:.4f}", end="")
            
            # 第一阶段：CR < 0.1
            if cr_value < self.CR_THRESHOLD:
                # print(" ✓ 通过第一阶段")
                processed_results['stage1_passed'][level] = {
                    'matrix': matrix_data,
                    'weights': weights.tolist(),
                    'CR': cr_value
                }
                processed_results['final_weights'][level] = weights.tolist()
            
            # 第二阶段：CR ≥ 0.1
            else:
                # CR > 0.3：严重偏离，直接剔除
                if cr_value > self.CR_ELIMINATION_THRESHOLD:
                    # print(f" ✗ 剔除（CR > {self.CR_ELIMINATION_THRESHOLD}）")
                    processed_results['eliminated'][level] = {
                        'matrix': matrix_data,
                        'CR': cr_value,
                        'reason': '严重偏离阈值'
                    }
                
                # 0.1 ≤ CR ≤ 0.3：尝试修正
                else:
                    # print(f" → 需要修正")
                    print(f"\n专家 {expert_name} 的 {level} 层级需要修正 (CR={cr_value:.4f})")
                    
                    # 查找逻辑不一致性
                    inconsistencies = self.find_logic_inconsistencies(matrix_data, level)
                    
                    if inconsistencies:
                        # 交互式修正
                        corrected_matrix, success = self.interactive_matrix_correction(
                            matrix_data, level, expert_name, inconsistencies
                        )
                        
                        if success:
                            corrected_weights = self.calculate_weights_geometric_mean(corrected_matrix)
                            corrected_consistency = self.consistency_check(corrected_matrix, corrected_weights)
                            
                            processed_results['stage2_corrected'][level] = {
                                'original_matrix': matrix_data,
                                'corrected_matrix': corrected_matrix,
                                'weights': corrected_weights.tolist(),
                                'original_CR': cr_value,
                                'corrected_CR': corrected_consistency['CR']
                            }
                            processed_results['final_weights'][level] = corrected_weights.tolist()
                            print(f"✓ 修正成功")
                        else:
                            print(f"✗ 修正失败，数据被剔除")
                            processed_results['eliminated'][level] = {
                                'matrix': matrix_data,
                                'CR': cr_value,
                                'reason': '修正失败'
                            }
                    else:
                        print(f"未发现明显逻辑问题，但CR偏高，数据被剔除")
                        processed_results['eliminated'][level] = {
                            'matrix': matrix_data,
                            'CR': cr_value,
                            'reason': '无明显逻辑问题但CR偏高'
                        }
        
        return processed_results
    
    def aggregate_expert_weights(self, expert_weights_list):
        """专家权重集结（几何平均法）"""
        if not expert_weights_list:
            return None
        
        # 转换为numpy数组
        weights_array = np.array(expert_weights_list)
        
        # 几何平均
        geometric_mean = np.power(np.prod(weights_array, axis=0), 1/len(expert_weights_list))
        
        # 归一化
        aggregated_weights = geometric_mean / np.sum(geometric_mean)
        
        return aggregated_weights
    
    def calculate_local_weights(self, aggregated_weights):
        """计算局部权重向量，分为3个部分，每个部分权重和为1"""
        local_weights = {}
        
        # 师生行为部分：C_1和C_2的权重合并后归一化
        behavior_weights = []
        if 'C_1' in aggregated_weights:
            behavior_weights.extend(aggregated_weights['C_1'].tolist())
        if 'C_2' in aggregated_weights:
            behavior_weights.extend(aggregated_weights['C_2'].tolist())
        
        if behavior_weights:
            # 归一化使权重和为1
            behavior_weights = np.array(behavior_weights)
            behavior_weights = behavior_weights / np.sum(behavior_weights)
            local_weights['师生行为'] = behavior_weights.tolist()
        
        # 教学话语部分：B_2和B_3的权重合并后归一化
        teaching_discourse_weights = []
        if 'B_2' in aggregated_weights:
            teaching_discourse_weights.extend(aggregated_weights['B_2'].tolist())
        if 'B_3' in aggregated_weights:
            teaching_discourse_weights.extend(aggregated_weights['B_3'].tolist())
        
        if teaching_discourse_weights:
            # 归一化使权重和为1
            teaching_discourse_weights = np.array(teaching_discourse_weights)
            teaching_discourse_weights = teaching_discourse_weights / np.sum(teaching_discourse_weights)
            local_weights['教学话语'] = teaching_discourse_weights.tolist()
        
        # 师生情绪部分：C_3和C_4的权重合并后归一化
        emotion_weights = []
        if 'C_3' in aggregated_weights:
            emotion_weights.extend(aggregated_weights['C_3'].tolist())
        if 'C_4' in aggregated_weights:
            emotion_weights.extend(aggregated_weights['C_4'].tolist())
        
        if emotion_weights:
            # 归一化使权重和为1
            emotion_weights = np.array(emotion_weights)
            emotion_weights = emotion_weights / np.sum(emotion_weights)
            local_weights['师生情绪'] = emotion_weights.tolist()
    
        return local_weights
    
    def process_all_experts(self, experts_data):
        """处理所有专家数据"""
        if not experts_data:
            print("错误：没有专家数据")
            return None
        
        # 存储有效的专家权重（用于集结）
        valid_weights = {
            'A': [],
            'B_1': [],
            'B_2': [],
            'B_3': [],
            'B_4': [],
            'C_1': [],  
            'C_2': [],  
            'C_3': [],  
            'C_4': []   
        }
        
        # 处理每个专家的数据
        all_expert_results = []
        for expert_data in experts_data:
            expert_result = self.two_stage_data_processing(expert_data)
            all_expert_results.append(expert_result)
            
            # 收集有效权重
            for level in valid_weights.keys():
                if level in expert_result['final_weights']:
                    valid_weights[level].append(expert_result['final_weights'][level])
        
        # 专家权重集结
        aggregated_weights = {}
        for level, weights_list in valid_weights.items():
            if weights_list:
                aggregated = self.aggregate_expert_weights(weights_list)
                aggregated_weights[level] = aggregated
        
        # 计算局部权重向量
        local_weight_vectors = self.calculate_local_weights(aggregated_weights)
        
        return {
            'local_weight_vectors': local_weight_vectors
        }
    
    def save_results(self, results, output_file=None):
        """保存结果到文件"""
        try:
            if output_file is None:
                # 确保result目录存在
                result_dir = r".\modules\result\weight"
                if not os.path.exists(result_dir):
                    os.makedirs(result_dir)
                
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                output_file = os.path.join(result_dir, f"local_weight_vectors_{timestamp}.json")
            
            # 保存所有局部权重向量到一个文件
            output_data = {
                "local_weight_vectors": results['local_weight_vectors']
            }
            
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(output_data, f, ensure_ascii=False, indent=2)
            return output_file
        except Exception as e:
            print(f"保存结果时出错: {e}")
            return None



if __name__ == "__main__":
    """主函数"""
    # 数据文件路径（可以根据实际情况修改）
    data_file = r".\test\ap_test\ap_test_1.json"
    calculator = AHPWeightCalculator(file_path=data_file)

    # 加载数据
    experts_data = calculator.load_data()
    if experts_data is None:
        print("experts_data is None")

    # 处理所有专家数据
    results = calculator.process_all_experts(experts_data)
    if results is None:
        print("results is None")

    # 保存结果
    output_file = calculator.save_results(results)
    print(output_file)