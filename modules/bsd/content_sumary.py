import openai 
import json
import os

class ClassNoteSummarizer:
    def __init__(self, api_key = None):
        # self.api = api_key or os.environ.get("DASHSCOPE_API_KEY", "")
        self.api = api_key
        self.client = openai.OpenAI(
            api_key=self.api,
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1")
    
    def read_draft(self, file_path) -> str:
        """读取口水稿文件内容
        
        Args:
            file_path: 文件路径，默认为固定路径
            
        Returns:
            str: 文件内容
            
        Raises:
            FileNotFoundError: 文件不存在
            Exception: 其他读取错误
        """
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                content = file.read()
            return content
        except FileNotFoundError:
            raise FileNotFoundError(f"找不到文件: {file_path}")
        except Exception as e:
            raise Exception(f"读取文件时出错: {str(e)}")
    
    def summarize_notes(self, content: str) -> str:
        """使用OpenAI总结课堂笔记"""

        prompt = f"""
# 任务
你的核心任务是仔细阅读并分析下方提供的课堂实录口水稿，将其精炼并整合为一段高度浓缩、逻辑连贯的课程内容总结。

# 输出结构与要素
你生成的段落必须自然地包含以下四个核心要素：
1.  章节背景: 明确课程来源，包括教材版本、学段年级和章节名称。必须以此信息作为段落的开头，格式可参考：“本课内容为……”。
2.  知识背景: 阐述本节知识点在整个学科知识体系或学习阶段中的宏观定位、作用与承接关系，语言力求精炼、准确。
3.  教学目标: 从学生的视角出发，凝练本节课旨在引导学生达成的主要学习目标，包括知识、技能与素养的提升。可参考表述：“通过本课学习，旨在引导学生发现……、认识……、理解……、并感悟……”。
4.  教学重点: 基于以上背景和目标，精准识别并陈述本节课的核心教学重点。必须以此信息作为段落的结尾，格式可参考：“基于此，本节课的教学重点是：……”。若有多个重点，请使用分号（；）分隔。

# 关键要求
- 无缝整合: 必须将上述四个要素无缝融合为一个逻辑通顺、行文流畅的独立段落。
- 结构要求: 段落必须以“本课内容为……”或类似表述起头，并以“基于此，本节课的教学重点是：……”或类似表述收尾。遵循首行缩进。
- 格式要求: 必须输出完整一段内容，严禁使用任何形式的列表（如 1, 2, 3）、分点符号（•）或JSON格式。
- 内容要求: 输出内容除了这段总结文字外，不应包含任何标题、解释、前言或任何其他额外标记。

#输出示例：
    本课数学内容为华东师大版《义务教育教科书·数学》九年级上册25.2.1概率及其意义。“概率及其意义”是初中阶段统计与概率领域两大主题之一,随机事件的概率的教学,要从小学阶段的定性描述逐渐走向初中阶段的定量分析,理解概率是对随机事件发生可能性大小的度量,让学生通过大量重复试验,发现随机事件发生频率的稳定性,感悟用频率估计概率的道理,会用频率估计概率。让学生认识一类简单随机事件,其所有可能发生结果的个数是有限的,每个可能结果发生的概率是相等的,在此基础上了解简单随机事件概率的计算方法,在这样的过程中,引导学生会从统计与概率的角度认识、理解和表达现实世界中大量存在的随机现象。基于此,本节课的教学重点是:在具体情境中理解概率及其意义;知道获得概率的方法有两种:大量重复试验,用频率的稳定值估计概率和理论分析的方法。

# 下面是你需要查看并总结的口水稿内容：
{content}
"""
        
        try:
            response = self.client.chat.completions.create(
                model="deepseek-v3",
                messages=[
                    {
                        "role": "system",
                        "content": "你是一个擅长总结和整理课堂笔记的学习助手。"
                    },
                    {
                        "role": "user",
                        "content": f"{prompt}"
                    }
                ],
                max_tokens=1500,
                temperature=0.5
            )
            
            return response.choices[0].message.content.strip()
        
        except Exception as e:
            raise Exception(f"调用OpenAI API时出错: {str(e)}")
    
    def get_result(self, file_path ) -> dict:
        """处理口水稿文件并返回JSON格式的回复"""
        try:
            # 读取文件
            original_content = self.read_draft(file_path)
            
            # 生成回复
            response = self.summarize_notes(original_content)
            
            # 返回JSON格式的结果
            result = {
                "status": "success",
                "file_path": file_path,
                "content_summary": response,
            }
            
            return result
        
        except Exception as e:
            # 返回错误信息的JSON格式
            error_result = {
                "status": "error",
                "file_path": file_path,
                "error_message": str(e),
            }
            return error_result




# 课堂内容总结
if __name__ == "__main__":
    # 设置你的OpenAI API密钥
    API_KEY = os.environ.get("DASHSCOPE_API_KEY", "")  # 请替换为你的实际API密钥
    # 创建总结器实例
    summarizer = ClassNoteSummarizer(api_key=API_KEY)

    try:
        # 处理口水稿文件
        file_path = r".\draft\mmexport1747634869973_processed_full_transcript.txt"
        response = summarizer.get_result(file_path)["content_summary"]
        print(response)
    except Exception as e:
        print(f"处理失败: {str(e)}")
