import openai 
import json
# modules.bsd.
from modules.bsd.content_sumary import ClassNoteSummarizer
from modules.bsd.calculate_score import ClassroomScorer
import os

class ClassAssessor:
    def __init__(self, api_key = None,weight_file_path=None,csv_files=None,file_path1=None):
        # self.api = api_key or os.environ.get("DASHSCOPE_API_KEY", "")
        self.api = api_key
        self.file_path1 = file_path1
        self.weight_file_path = weight_file_path
        self.csv_files = csv_files
        self.client = openai.OpenAI(
            api_key=self.api,
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1")
        
    
    def read_scores(self) -> tuple:
        """读取课堂评估成绩，返回排序后的各维度分数字典和综合得分"""
        try:
            scorer = ClassroomScorer(self.weight_file_path,self.csv_files)
            scores = scorer.get_scores()  # 返回 [师生行为, 教学话语, 师生情绪]
            print("##############",scores)
            # 提取各维度分数
            behavior_score = scores[0]  # 师生行为
            ability_score = scores[1]   # 教学话语(能力维度)
            emotion_score = scores[2]   # 师生情绪
            
            # 计算综合得分(三个维度的平均值)
            comprehensive_score = (behavior_score + ability_score + emotion_score) / 3
            
            # 创建维度分数字典
            dimension_scores = {
                '行为维度': behavior_score,       # 行为维度
                '能力维度': ability_score,        # 能力维度  
                '情绪维度': emotion_score         # 情绪维度
            }
            
            # 按分数从高到低排序字典
            sorted_scores = dict(sorted(dimension_scores.items(), key=lambda x: x[1], reverse=True))
            
            # 返回元组：(排序后的维度分数字典, 综合得分)
            return sorted_scores, comprehensive_score
            
        except FileNotFoundError as e:
            raise FileNotFoundError(f"找不到必要的数据文件: {str(e)}")
        except Exception as e:
            raise Exception(f"读取成绩时出错: {str(e)}")

    
    def assess_content(self) -> str:
        """使用OpenAI对课堂进行综合评价"""
        reader = ClassNoteSummarizer(api_key=self.api)
        # content = reader.read_draft(file_path=".\draft\mmexport1747634869973_processed_full_transcript.txt")  # 读取口水稿内容
        content = reader.read_draft(self.file_path1)  # 读取口水稿内容

        sorted_scores, comprehensive_score = self.read_scores()
        # 获取排序后的所有维度信息
        sorted_items = list(sorted_scores.items())
        
        # 获取各个维度的键名和分数
        highest_score_key, highest_score_value = sorted_items[0]    # 最高分
        middle_score_key, middle_score_value = sorted_items[1]      # 中间分
        lowest_score_key, lowest_score_value = sorted_items[2]      # 最低分

        prompt = f"""
# 任务
你的核心任务是通过3个维度的成绩以及综合得分，对课堂进行高度浓缩、逻辑连贯的综合评价。

# 输出结构与要素
你生成的段落必须自然地包含以下三个核心要素：
1.  简要概括：通过三个维度的分数以及综合得分，先简单对课堂表现进行简短概括。具体为：“基于教学评估数据分析，本节课整体表现...，...，综合评分 {int(comprehensive_score)} 分。从各维度来看，{highest_score_key} ({int(highest_score_value)}) 分表现最为突出，该节课很好地...；{middle_score_key} ({int(middle_score_value)}) 分也有较好的表现，...；{lowest_score_key}有一定的改进空间，需要...。”
2.  具体优点：具体详细地展开这节课的优点加以阐述。具体为：“具体地，该节课中教师通过...，将...等多种教学方式有机融合，为学生设计了...的学习体验。...是本节课的突出亮点，教师善于通过...，通过...。...中，教师高度专注...，充分体现了...，展现了...。{lowest_score_key}方面，...。”
3.  指出不足：指出该课程的不足以及改进建议。具体为：“但对照优质课标准，在...方面仍有提升空间。建议...。此外，课堂中出现...的情况，建议...采用...，通过...，鼓励...，...。同时可以...，逐步培养...，促进...。”

# 关键要求
- 背景要求: 必须先阅读口水稿内容，了解该课堂中老师采用的教学方式，以及学生的学习情况。知晓老师的教学特点、课堂中值得表扬学习的方面，以及仍有不足、需要加以改进的缺点。
- 结构要求: 一共3个核心要素，每个要素作为一段，最终生成3段内容，每段都必须以制表符(\t)或4个空格开头实现首行缩进，且段与段之间不要用空行。每段内容的格式遵从每个要素中"具体为："后面的内容。
- 内容要求: 第一段的主语是教师，宾语是学生，“需要加强情感态度价值观的渗透”实际上是“（教师）需要加强（对学生）情感态度价值观的渗透”。第二段只说明优点，不指出任何不足。第三段提出的首个问题必须是{lowest_score_key}方面的问题。
- 格式要求: 严禁使用任何形式的列表（如 1, 2, 3）、分点符号（•）或JSON格式。 输出内容除了这段文字外，不应包含任何标题、解释、前言或任何其他额外标记。


#输出示例：
\t基于教学评估数据分析,本节课整体表现优秀,各项指标较为契合优质课的标准,综合评分 88 分。从各维度来看,能力维度 (93分) 表现最为突出,该节课很好地关注到了学生关键能力的发展;行为维度 (87分) 也有较好的一表现,呈现出多种教学方式的有机融合;情感维度有一定的改进空间,需要加强情感态度价值观的渗透。
\t具体地,该节课中教师通过精心设计的教学环节,将知识讲授、自主探究、合作交流等多种教学方式有机融合,为学生创设了多层次、立体化的学习体验。高效互动是本节课的突出亮点,教师善于通过递进式提问引导学生深入思考,并通过积极的评价提升学生参与度。互动过程中,教师高度关注学生分析论证、表达交流和归纳总结等核心能的培养,充分体现了优质数学课的教学特点,展现了教师深厚的专业素养。情感维度方面,整堂课学生都保持着高涨的学习热情,注意力高度集中,师生互动自然流畅,整体氛围良好。
\t但对照优质课标准,在情感态度价值观培养和知识迁移创新方面仍有提升空间。建议适当增加开放性实践任务的设计比重,如引导学生发现并解决校园生活中的概率问题,通过真实情境的创设,帮助其深刻体会数学的实际应用价值,从而更好地激发学习兴趣,培养创新应用能力。此外,课堂中学生未出现主动提问的情况,建议教师后续教学中采用启发式提问策略,通过创设问题情境、预留思考时间等方式,鼓励学生自主发现问题、大胆提出疑问。同时可以建立相应的激励机制,逐步培养学生的问题意识和质疑精神,促进其批判性思维的发展。

# 下面是你需要查看的口水稿内容：
{content}
"""
        
        try:
            response = self.client.chat.completions.create(
                model="deepseek-v3",
                messages=[
                    {
                        "role": "system",
                        "content": "你是一个擅长对课堂进行多方面综合评价的评估助手。"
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
                "comprehensive_assessment": response,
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
    API_KEY = os.environ.get("DASHSCOPE_API_KEY", "")

    # csv_files = {
    #     '师生行为': r".\doc\师生行为.csv",
    #     '话语形式': r".\doc\话语形式.csv",
    #     '话语功能': r".\doc\话语功能.csv",
    #     '师生情绪': r".\doc\师生情绪1.csv"
    # }

    csv_files = {
        '师生行为': r"D:\pycharm\project_bsd\pythonProject4\师生情绪与行为\20251113185207_师生行为.csv",
        '话语形式': r"D:\pycharm\project_bsd\pythonProject4\话语形式分析结果\话语形式_总结_20251113185207.csv",
        '话语功能': r"D:\pycharm\project_bsd\pythonProject4\话语功能分析结果\话语功能_分类结果汇总_20251113185207.csv",
        '师生情绪': r"D:\pycharm\project_bsd\pythonProject4\师生情绪与行为\20251113185207_师生情绪.csv"
    }

    weight_file_path = r'.\result\weight\local_weight_vectors_20250801_115218.json'
    file_path1 = ".\draft\mmexport1747634869973_processed_full_transcript.txt" # 口水稿
    # 创建总结器实例
    assessor = ClassAssessor(api_key=API_KEY,csv_files=csv_files,weight_file_path=weight_file_path,file_path1=file_path1)

    # reader = ClassNoteSummarizer(api_key=API_KEY)
    # content = reader.read_draft(file_path=".\draft\mmexport1747634869973_processed_full_transcript.txt")  # 读取口水稿内容

    try:
        # 处理口水稿文件
        reponse = assessor.assess_content()["comprehensive_assessment"]
        # reponse = assessor.assess_content()
        print(reponse)
    except Exception as e:
        print(f"处理失败: {str(e)}")