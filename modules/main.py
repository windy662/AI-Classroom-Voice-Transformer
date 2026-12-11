# -*- coding: utf-8 -*-
import base64
import hashlib
import hmac
import json
import os
import time
from httpx import Client
import requests
import urllib
import csv
import io
from openai import OpenAI
from collections import Counter
from moviepy.video.io.VideoFileClip import VideoFileClip

# 讯飞语音识别API配置
lfasr_host = 'https://raasr.xfyun.cn/v2/api'
api_upload = '/upload'
api_get_result = '/getResult'

class audio_to_data():   
    
    def __init__(self, appid, secret_key, upload_file_path, llm_api, duration_seconds=None):
        self.appid = appid
        self.secret_key = secret_key
        self.client = Client()
        self.upload_file_path = upload_file_path
        self.llm_api = llm_api
        self.duration_seconds = duration_seconds
        self.sentences_activity = []
        self.sentences_paragraphs = []
        self.llm = OpenAI(
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            api_key=self.llm_api,
        )
        
    def movie_to_audio(self, mp4_file, wav_file, duration_seconds=None):
        """
        使用 MoviePy 将 MP4 文件转换为 WAV 文件。
        :param mp4_file: 输入的 MP4 文件路径
        :param wav_file: 输出的 WAV 文件路径
        :param duration_seconds: （测试可选）保存音频时长（秒），如果为None则保存全部音频
        """
        try:
            # 检查输入文件是否存在
            if not os.path.exists(mp4_file):
                print(f"错误: 输入文件不存在: {mp4_file}")
                return False

            # 确保输出目录存在
            output_dir = os.path.dirname(wav_file)
            if output_dir and not os.path.exists(output_dir):
                os.makedirs(output_dir)
                print(f"目录 '{output_dir}' 不存在，已自动创建。")

            # 加载视频文件
            video_clip = VideoFileClip(mp4_file)

             # 根据 duration_seconds 截取视频
            if duration_seconds is not None and duration_seconds > 0:
                print(f"将截取视频的前 {duration_seconds} 秒进行处理。")
                # 确保截取时间不超过视频总时长
                end_duration = min(duration_seconds, video_clip.duration) 
                video_clip = video_clip.subclipped(0, end_duration)

            # 检查视频是否包含音频轨道
            if video_clip.audio is None:
                print("错误: 视频文件不包含音频轨道")
                video_clip.close()
                return False

            # 提取音频部分
            audio_clip = video_clip.audio

            # 将音频写入WAV文件
            audio_clip.write_audiofile(wav_file, codec='pcm_s16le')

            # 关闭文件，释放资源
            audio_clip.close()
            video_clip.close()

            return True
        except FileNotFoundError as e:
            print(f"文件错误: {e}")
            return False
        except Exception as e:
            print(f"转换失败: {e}")
            return False

    def process_audio_file(self):
        """
        处理音频文件的语音识别
        Returns:
            dict: API返回的结果，如果失败返回None
        """
        # 生成同名的wav文件路径，保存在.audio目录下
        base_name = os.path.basename(self.upload_file_path)
        file_name_without_ext = os.path.splitext(base_name)[0]
        audio_dir = "audio"
            
        # 确保.auido目录存在
        if not os.path.exists(audio_dir):
            os.makedirs(audio_dir)
                
        wav_file_path = os.path.join(audio_dir, f"{file_name_without_ext}.wav")
            
        # 转换视频为音频
        self.movie_to_audio(self.upload_file_path, wav_file_path, self.duration_seconds)
                
        # 更新upload_file_path为转换后的音频文件路径
        self.upload_file_path = wav_file_path
        # print(f"音频文件准备就绪: {self.upload_file_path}")
        
        # 主要处理流程
        ts = str(int(time.time()))
        signa = self.get_signa(ts)
    
        # 上传文件
        upload_resp = self.upload_file(ts, signa)
        if not upload_resp:
            return None
    
        # 获取识别结果
        order_id = upload_resp['content']['orderId']
        result = self.get_recognition_result(ts, signa, order_id)
    
        # print("\n--- 原始返回结果 ---")
        # print(result)
    
        # 保存处理结果
        if result['content']['orderInfo']['status'] == -1:
            nlp_json = self.save_processed_result(result)
        
            # 自动生成句子级别CSV
            base_name = os.path.basename(self.upload_file_path)
            file_name_without_ext = os.path.splitext(base_name)[0]
            json_path = os.path.join("result", f"{file_name_without_ext}_processed.json")
            self._processing_sentences(json_path)
            # nlp需要的文件
            csv_file = self.json_to_sentences_csv(json_path)
            # cv需要的json
            cv_json = self.json_to_sentences_cv_json()
            cv_output_path = os.path.join("result", f"{file_name_without_ext}_processed_cv.json")
            output_dir = os.path.dirname(cv_output_path)
            if output_dir and not os.path.exists(output_dir):
                os.makedirs(output_dir)
            with open(cv_output_path, 'w', encoding='utf-8') as f:
                json.dump(cv_json, f, ensure_ascii=False, indent=4)
            return [cv_json, csv_file, cv_output_path, nlp_json]
        else:
            print("任务未成功完成或已失败，不保存处理结果。")
    
  
    def get_signa(self, ts):
        """生成签名"""
        m2 = hashlib.md5()
        m2.update((self.appid + ts).encode('utf-8'))
        md5 = m2.hexdigest()
        md5 = bytes(md5, encoding='utf-8')
        signa = hmac.new(self.secret_key.encode('utf-8'), md5, hashlib.sha1).digest()
        signa = base64.b64encode(signa)
        signa = str(signa, 'utf-8')
        return signa
    
    def upload_file(self, ts, signa):
        """上传音频文件"""
        print("--- 上传部分 ---")
        file_len = os.path.getsize(self.upload_file_path)
        file_name = os.path.basename(self.upload_file_path)

        param_dict = {
            'appId': self.appid,
            'signa': signa,
            'ts': ts,
            "fileSize": file_len,
            "fileName": file_name,
            "duration": "200",
            "pd": "edu",  # 领域参数
            "roleType": "1",
            "roleNum": "2" # 角色数量
        }
        print("upload参数:", param_dict)
        
        with open(self.upload_file_path, 'rb') as f:
            data = f.read(file_len)

        response = requests.post(
            url=lfasr_host + api_upload + "?" + urllib.parse.urlencode(param_dict),
            headers={"Content-type": "application/json"}, 
            data=data
        )
        print("upload_url:", response.request.url)
        result = json.loads(response.text)
        print("upload resp:", result)

        if result['code'] != '000000':
            print(f"上传失败! 错误信息: {result.get('descInfo')}")
            return None
        return result
    
    def get_recognition_result(self, ts, signa, order_id):
        """获取识别结果"""
        param_dict = {
            'appId': self.appid,
            'signa': signa,
            'ts': ts,
            'orderId': order_id,
            'resultType': "transfer,predict"
        }
        print("\n--- 查询部分 ---")
        print("get result参数:", param_dict)

        status = 3
        while status == 3:
            response = requests.post(
                url=lfasr_host + api_get_result + "?" + urllib.parse.urlencode(param_dict),
                headers={"Content-type": "application/json"}
            )
            result = json.loads(response.text)
            status = result['content']['orderInfo']['status']
            print(f"status={status}, desc: {result['descInfo']}")
            if status == 4:
                print(f"任务失败, orderId: {order_id}")
                break
            time.sleep(5)
        
        return result
    
    def save_processed_result(self,api_response):
        """保存处理后的结果"""
        base_name = os.path.basename(self.upload_file_path)
        file_name_without_ext = os.path.splitext(base_name)[0]
        output_path = os.path.join("result", f"{file_name_without_ext}_processed.json")
        
        print(f"\n--- 正在处理并保存结果 -> {output_path} ---")
        try:
            # 保存原始返回结果为txt文件
            raw_output_path = os.path.join("result", f"{file_name_without_ext}_raw_response.txt")
            
            output_dir = os.path.dirname(output_path)
            if output_dir and not os.path.exists(output_dir):
                os.makedirs(output_dir)
                print(f"目录 '{output_dir}' 不存在，已自动创建。")
            
            # 可选是否保存原始返回结果
            # with open(raw_output_path, 'w', encoding='utf-8') as f:
            #     f.write(json.dumps(api_response, ensure_ascii=False, indent=4))
            # print(f"原始返回结果已保存到: {raw_output_path}")
            
            content = api_response.get('content', {})
            order_result_str = content.get('orderResult')
            if not order_result_str:
                print("错误: 未找到 'orderResult' 字段用于处理。")
                return

            order_data = json.loads(order_result_str)
            segments = order_data.get('lattice2', [])
            if not segments:
                print("错误: 'lattice2' 字段为空，无法处理。")
                return

            all_detailed_paragraphs = []
            for segment in segments:
                speaker_id = segment.get('spk', 'unknown')
                para_start_time = int(segment.get('begin', 0))
                para_end_time = int(segment.get('end', 0))
                rt_list = segment.get('json_1best', {}).get('st', {}).get('rt', [])

                if rt_list:
                    ws_list = rt_list[0].get('ws', [])
                    para_text = "".join([word.get('cw', [{}])[0].get('w', '') for word in ws_list])
                    word_details = [{
                        "text": word.get('cw', [{}])[0].get('w', ''),
                        "start_ms": int(word.get('wb', 0)),
                        "end_ms": int(word.get('we', 0)),
                        "spk": speaker_id
                    } for word in ws_list]

                    all_detailed_paragraphs.append({
                        "paragraph_text": para_text,
                        "words": word_details,
                        "spk": speaker_id,
                        "start_ms": para_start_time,
                        "end_ms": para_end_time
                    })

            # json格式保存
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(all_detailed_paragraphs, f, ensure_ascii=False, indent=4)
            # print(f"处理后的结果已成功保存到: {output_path}")
            return output_path
        except Exception as e:
            print(f"处理并保存结果时发生错误: {e}")

    def ms_to_mmss(self,ms):
        """
        将毫秒转换为MM:SS格式
    
        Args:
            ms (int): 毫秒数
    
        Returns:
            str: MM:SS格式的时间字符串
        """
        try:
            total_seconds = int(ms) // 1000
            minutes = total_seconds // 60
            seconds = total_seconds % 60
            return f"{minutes:02d}:{seconds:02d}"
        except (ValueError, TypeError):
            return "00:00"
        
    def _processing_sentences(self, json_file_path):
        """处理语音转写的json文件->段落"""
        # 读取JSON文件
        with open(json_file_path, 'r', encoding='utf-8') as json_file:
            data = json.load(json_file)

        # 统计发言人信息
        spk_counts = Counter()
        for paragraph in data:
            if 'words' in paragraph:
                spks_in_paragraph = [word['spk'] for word in paragraph['words'] if 'spk' in word]
                spk_counts.update(spks_in_paragraph)

        # 确定角色映射
        spk_map = {}
        if len(spk_counts) == 2:
            teacher_spk = spk_counts.most_common(1)[0][0]
            for spk in spk_counts.keys():
                if spk == teacher_spk:
                    spk_map[spk] = "老师"
                else:
                    spk_map[spk] = "学生"
        else:
            print(f"警告：检测到 {len(spk_counts)} 个发言人，无法自动分配'老师'和'学生'角色。将使用原始spk值。")
            spk_map = {spk: spk for spk in spk_counts.keys()}
    
        # 句子结束标点符号
        sentence_end_punctuation = {'。', '？', '！', '.', '?', '!'}
    
        sentences = []
        current_sentence = {
            'spk': None,
            'start_ms': None,
            'end_ms': None,
            'text': ''
        }
     
        # 遍历所有段落和词汇，直接构建句子
        for paragraph in data:
            if 'words' in paragraph:
                para_start_ms = paragraph.get('start_ms')
                para_end_ms = paragraph.get('end_ms')
                for word in paragraph['words']:
                    mapped_spk = spk_map.get(word.get('spk'), '未知')
                    word_text = word['text']
                
                    # 如果是新的说话人或者当前句子为空，开始新句子（句子时间取段落时间）
                    if current_sentence['spk'] != mapped_spk or current_sentence['spk'] is None:
                        # 如果当前句子不为空，保存它
                        if current_sentence['text'].strip():
                            sentences.append(current_sentence.copy())
                    
                        # 开始新句子
                        current_sentence = {
                            'spk': mapped_spk,
                            'start_ms': para_start_ms,
                            'end_ms': para_end_ms,
                            'text': word_text
                        }
                    else:
                        # 同一说话人，继续当前句子
                        current_sentence['text'] += word_text
                
                    # 检查是否遇到句子结束标点
                    if word_text in sentence_end_punctuation:
                        # 保存当前句子
                        if current_sentence['text'].strip():
                            sentences.append(current_sentence.copy())
                    
                        # 重置当前句子
                        current_sentence = {
                            'spk': None,
                            'start_ms': None,
                            'end_ms': None,
                            'text': ''
                        }
                # 段落结束，若当前句子未以标点结束也需要收尾，避免跨段落串联
                if current_sentence['text'].strip():
                    sentences.append(current_sentence.copy())
                current_sentence = {
                    'spk': None,
                    'start_ms': None,
                    'end_ms': None,
                    'text': ''
                }
    
        # 处理最后一个句子（如果没有以标点结束）
        if current_sentence['text'].strip():
            sentences.append(current_sentence)

        # 过滤->分段落->添加活动标签
        sentences_filter = self.batch_llm_filter(sentences)
        self.sentences_paragraphs = self._merge_paragraphs(sentences_filter)
        self.sentences_activity = self.batch_llm_identity_activity(self.sentences_paragraphs)
        
    def json_to_sentences_cv_json(self):
        """
        将JSON文件转换为CV需要JSON格式
        """
        sentences = self.sentences_activity
        # 组装期望的返回结构：时间单位为秒，paragraphNum 固定为 0
        video_text = []
        for s in sentences:
            # 安全转换毫秒到秒
            try:
                begin_ms = int(s.get('start_ms') if s.get('start_ms') is not None else 0)
            except (ValueError, TypeError):
                begin_ms = 0
            try:
                end_ms = int(s.get('end_ms') if s.get('end_ms') is not None else 0)
            except (ValueError, TypeError):
                end_ms = begin_ms
            begin_sec = begin_ms // 1000
            end_sec = end_ms // 1000

            spk_label = s.get('spk', '')
            # 角色编号：老师=1，学生=2
            role_num = "2" if spk_label == "学生" else "1"
            role_name = "学生" if role_num == "2" else "老师"

            video_text.append({
                "beginTime": begin_sec,
                "endTime": end_sec,
                "paragraphNum": 0,
                "role": role_num,
                "roleName": role_name,
                "sentenceContent": s.get('text', '')
            })

        return {"videoText": video_text}

    def json_to_sentences_csv(self, json_file_path, output_csv_path=None):
        """
        将JSON文件转换为句子级别的CSV文件
    
        Args:
            json_file_path (str): 输入的JSON文件路径
            output_csv_path (str): 输出的CSV文件路径，如果为None则自动生成
    
        Returns:
            str: 输出文件路径，如果失败返回None
        """
    
        # 如果没有指定输出文件路径，则自动生成
        if output_csv_path is None:
            base_name = os.path.splitext(json_file_path)[0]
            output_csv_path = base_name + '_sentences.csv'
    
        try:
            sentences = self.sentences_activity
        
            # 确保输出目录存在
            output_dir = os.path.dirname(output_csv_path)
            if output_dir and not os.path.exists(output_dir):
                os.makedirs(output_dir)
        
            # 写入CSV文件
            with open(output_csv_path, 'w', newline='', encoding='utf-8-sig') as csv_file:
                writer = csv.writer(csv_file)
            
                # 写入表头
                writer.writerow(['时间', '角色', '内容'])
                
                # 写入句子数据
                for sentence in sentences:
                    writer.writerow([
                    self.ms_to_mmss(sentence['start_ms']),
                    sentence['spk'],
                    sentence['text']
                ])
        
            print(f"句子级别CSV转换完成！文件已保存到: {output_csv_path}")
            return output_csv_path
        
        except FileNotFoundError:
            print(f"错误：找不到文件 {json_file_path}")
            return None
        except json.JSONDecodeError:
            print(f"错误：JSON文件格式不正确 {json_file_path}")
            return None
        except Exception as e:
            print(f"转换过程中发生错误: {str(e)}")
            return None

    def batch_llm_filter(self, sentences, batch_size=50):
        """
        批量处理句子进行LLM过滤优化
        """
        if not sentences:
            return sentences
        
        filtered_sentences = []
        
        # 分批处理
        for i in range(0, len(sentences), batch_size):
            batch = sentences[i:i + batch_size]
            
            # 构建批次文本
            batch_text = ""
            for j, sentence in enumerate(batch):
                batch_text += f"{sentence['spk']},{sentence['start_ms']},{sentence['end_ms']},\"{sentence['text']}\"\n"
            
            try:
                # 调用LLM过滤
                filtered_text = self.llm_filter(batch_text)
                
                # 解析过滤后的文本
                filtered_lines = filtered_text.strip().split('\n')
                
                # 重新构建句子对象
                for k, line in enumerate(filtered_lines):
                    if line.strip():
                        try:
                            # 使用CSV模块解析行，更好地处理包含逗号的文本
                            csv_reader = csv.reader(io.StringIO(line))
                            row = next(csv_reader, None)
                            
                            if row and len(row) >= 4:
                                spk = row[0].strip()
                                start_ms = row[1].strip()
                                end_ms = row[2].strip()
                                text = row[3].strip()
                                
                                filtered_sentence = {
                                    'spk': spk,
                                    'start_ms': start_ms,
                                    'end_ms': end_ms,
                                    'text': text
                                }
                                filtered_sentences.append(filtered_sentence)
                            else:
                                # 如果解析失败，保留原始句子
                                if k < len(batch):
                                    filtered_sentences.append(batch[k])
                        except Exception as e:
                            print(f"解析过滤结果时出错: {e}")
                            # 如果解析失败，保留原始句子
                            if k < len(batch):
                                filtered_sentences.append(batch[k])
                                
            except Exception as e:
                print(f"LLM过滤批次 {i//batch_size + 1} 时出错: {e}")
                # 如果LLM过滤失败，保留原始批次
                filtered_sentences.extend(batch)
                
            print(f"已处理批次 {i//batch_size + 1}/{(len(sentences) + batch_size - 1)//batch_size}")
        
        return filtered_sentences

    def llm_filter(self, text):
        """
        过滤优化句子
        """
        client = self.llm
        prompt_content = f"""
你的任务是利用上下文信息修复从课堂录音转文本的CSV表格中的识别噪声。请仔细阅读以下CSV表格内容，并按照给定的步骤进行修复：

输入格式：每行为CSV格式：说话人,开始时间,结束时间,"文本内容"
输出格式：请保持完全相同的CSV格式，每行格式为：说话人,开始时间,结束时间,"修复后的文本内容"

识别噪声定义如下：
- 内容错误：被错误识别的词语，特别是那些听起来相似但意义不符的词，以及被严重误判的与上下文毫不相关的词。
- 缺失内容：结果中遗漏的单词、短语或整个句子。
- 多余内容：由背景噪音、口误或识别错误产生的无意义词汇（如'噢没'、'嗯嗯嗯'）和不必要的重复词语。

修复步骤如下：
1. 通读整个文本内容，了解整体的课程主题和上下文逻辑。
2. 逐行检查文本，识别出上述定义的识别噪声。
3. 对于内容错误，分析前后文逻辑，并尝试衔接上下文。
4. 对于缺失内容，分析前后文逻辑，尝试修复缺失部分，使上下文逻辑连贯。
5. 对于多余内容，结合上下文尝试删除（该部分需谨慎判断）。
6. 再次检查修复后的文本，确保整体逻辑连贯、语义清晰。

重要要求：
- 你的修改需谨慎，不要随意删除原意，不允许随意修改原意。
- 当出现整行内容都需要删除时，"时间和角色信息也不需要输出"!
- 必须保持CSV格式不变。
- 只输出修复后的CSV内容，不要添加任何解释或其他文字。

下面是你需要处理的CSV数据：
{text}
        """
        response_content = client.chat.completions.create(
            model="deepseek-v3",
            messages=[
                {"role": "system", "content": "你是一个专业的文本修复助手，你的任务是修复文本中的错误。"},
                {"role": "user", "content": prompt_content}
            ],
            temperature=0.5,
        )
        text_role = response_content.choices[0].message.content
        prompt_role = f"""
# 核心目标
你的任务是找到可能的角色分配错误，并修正。

# 角色分配错误的定义
说话人错误：指某一句对话的内容，根据上下文判断，明显不符合其当前被分配的角色（例如，老师在讲解知识，但角色被标记为“学生”；或学生在回答问题，但角色被标记为“老师”）。

# 修正步骤如下：
通读整个对话内容，了解课程的整体主题、以及师生之间互动的逻辑流程。
逐行阅读文本，并结合上下文语境，判断当前行指定的“说话人”是否正确。
如果发现某行的说话人角色分配错误，请将其修正为正确的角色（例如，将“学生”修正为“老师”）。
在整个过程中，确保“开始时间”、“结束时间”和“文本内容”这三列的数据保持原样，不做任何修改。
再次检查修正后的结果，确保角色分配符合整体对话逻辑。

重要要求：
你的唯一任务是修正第一列的“说话人”信息。
严禁以任何形式修改、删除或增补“文本内容”列的原始文字。
必须保持CSV格式不变。
只输出修正后的CSV内容，不要添加任何解释或其他文字。

输入格式： 每行为CSV格式：说话人,开始时间,结束时间,"文本内容" 输出格式： 请保持完全相同的CSV格式，每行格式为：修正后的说话人,开始时间,结束时间,"原始文本内容"

下面是你需要处理的内容：
{text_role}
        """
        response_role = client.chat.completions.create(
            model="deepseek-v3",
            messages=[
                {"role": "system", "content": "你是一个专业文本角色分配修复助手，你的任务是修复文本中错误的角色分配。"},
                {"role": "user", "content": prompt_role}
            ],
            temperature=0.5,
        )
        
        return response_role.choices[0].message.content
    
    def _merge_paragraphs(self, sentences):
        """
        根据规则合并连续的句子（段落）。
        规则：上下句间隔停顿2秒以内且角色相同。
        """
        if not sentences:
            return []

        # 停顿时间的阈值(ms)
        pause_threshold_ms = 2000
        
        merged_sentences = []
        # 将第一句直接作为合并的基础
        current_merged_sentence = sentences[0].copy()

        for i in range(1, len(sentences)):
            next_sentence = sentences[i]
            
            # 检查说话人和时间戳是否有效，以防数据缺失
            if current_merged_sentence['spk'] is None or next_sentence['spk'] is None or \
               current_merged_sentence['end_ms'] is None or next_sentence['start_ms'] is None:
                # 如果信息不全，则不合并，直接保存上一段
                merged_sentences.append(current_merged_sentence)
                current_merged_sentence = next_sentence.copy()
                continue

            # 计算两句话之间的停顿时间
            try:
                pause_duration = int(next_sentence['start_ms']) - int(current_merged_sentence['end_ms'])
            except (ValueError, TypeError):
                # 如果时间戳格式错误，则不合并
                merged_sentences.append(current_merged_sentence)
                current_merged_sentence = next_sentence.copy()
                continue
            
            # 判断是否满足合并条件
            if current_merged_sentence['spk'] == next_sentence['spk'] and pause_duration <= pause_threshold_ms:
                # 合并text，并更新end_ms
                current_merged_sentence['text'] += next_sentence['text']
                current_merged_sentence['end_ms'] = next_sentence['end_ms']
            else:
                # 如果不满足条件，则将当前已合并的句子存入结果列表
                merged_sentences.append(current_merged_sentence)
                # 将下一句作为新的合并基础
                current_merged_sentence = next_sentence.copy()

        # 将最后一个正在处理的句子添加到结果中
        merged_sentences.append(current_merged_sentence)
        
        return merged_sentences
    
    def batch_llm_identity_activity(self, sentences, batch_size=50):
        """
        批量使用LLM进行活动识别
        """
        if not sentences:
            return sentences
        
        recognized_sentences = []
        
        # 分批处理
        for i in range(0, len(sentences), batch_size):
            batch = sentences[i:i + batch_size]
            
            # 构建批次文本
            batch_text = ""
            for j, sentence in enumerate(batch):
                batch_text += f"{sentence['spk']},{sentence['start_ms']},{sentence['end_ms']},\"{sentence['text']}\"\n"
            
            try:
                # 调用LLM识别
                filtered_text = self._llm_identify_activity(batch_text)
                
                # 解析文本
                filtered_lines = filtered_text.strip().split('\n')
                
                # 重新构建句子对象
                for k, line in enumerate(filtered_lines):
                    if line.strip():
                        try:
                            # 使用CSV模块解析行，更好地处理包含逗号的文本
                            csv_reader = csv.reader(io.StringIO(line))
                            row = next(csv_reader, None)
                            
                            if row and len(row) >= 4:
                                spk = row[0].strip()
                                start_ms = row[1].strip()
                                end_ms = row[2].strip()
                                text = row[3].strip()
                                
                                filtered_sentence = {
                                    'spk': spk,
                                    'start_ms': start_ms,
                                    'end_ms': end_ms,
                                    'text': text
                                }
                                recognized_sentences.append(filtered_sentence)
                            else:
                                # 如果解析失败，保留原始句子
                                if k < len(batch):
                                    recognized_sentences.append(batch[k])
                        except Exception as e:
                            print(f"解析过滤结果时出错: {e}")
                            # 如果解析失败，保留原始句子
                            if k < len(batch):
                                recognized_sentences.append(batch[k])
                                
            except Exception as e:
                print(f"LLM过滤批次 {i//batch_size + 1} 时出错: {e}")
                # 如果LLM识别失败，保留原始批次
                recognized_sentences.extend(batch)
                
            print(f"已处理批次 {i//batch_size + 1}/{(len(sentences) + batch_size - 1)//batch_size}")
        
        return recognized_sentences
    
    def _llm_identify_activity(self, sentences):
        """
        使用LLM进行活动识别
        """
        client = self.llm
        prompt = f"""
# 角色
你是一位经验丰富的AI教学分析师。你的核心能力是阅读纯对话的课堂实录，并准确地推断出在对话间隙中发生的、未被明确记录的课堂教学活动。

# 核心目标
你的任务是处理一份只包含师生对话的课堂文字稿。你需要分析对话的流程和逻辑，在适当的位置插入描述课堂活动的标注。最终，将完整的、包含对话和推断活动的流程，以指定的JSON格式输出。

# “活动”的定义：
你需要标记出来的“活动”不是指任何物理动作，而是特指以学生为主体、旨在达成特定学习目标的、有组织的且需要耗时的教学环节或学习任务。
- 时间性: 活动需要持续在一定时间段内
- 目的性: 活动必须服务于一个明确的教学目的，例如巩固知识、探索新概念、训练技能等。
- 任务驱动: 活动的核心是学生需要完成一项具体的学习任务，而不仅仅是做出一个简单的身体反应。
- 智力参与: 活动要求学生进行思考、分析、讨论、计算、创作、练习或实验等与学科内容相关的智力劳动。

# 推理逻辑与核心步骤
原始稿件中没有现成的活动标签，你必须通过以下逻辑推理出活动的存在：
1. 识别活动的“触发指令”:
一段教学活动几乎总是在老师发出一个明确的指令后开始。你需要对老师的发言高度敏感，捕捉那些要求学生行动的句子。
触发指令的例子:
- 个人任务: “请大家独立思考一下”、“现在给大家5分钟，完成手上的练习”、“同学们自己默读一遍课文”。
- 小组任务: “请前后桌的同学讨论一下”、“现在以小组为单位，合作完成这个实验”、“你们可以互相交流一下看法”。
- 简单指令: “开始！”，“动手操作一下”。

2. 识别活动的“结束信号”:
在学生执行指令（即活动期间）后，老师会再次发言，将课堂的焦点拉回集体教学。这个发言就是活动结束的信号。
结束信号的例子:
- 时间结束: “好，时间到”、“停”、“OK, stop”。
- 征集成果: “哪位同学愿意分享一下你的看法？”、“都完成了吗？我们一起来核对答案”、“哪个小组派代表来展示？”。
- 状态观察: “我看大部分同学都已经写完了”、“讨论得很热烈嘛”。

3. 推断并生成活动:
首先请注意触发指令的end_ms和结束信号的start_ms之间需要有较长（30000ms及以上）的时间间隔。否则不算一个活动。
定位: 活动就发生在“触发指令”和“结束信号”这两段对话之间。
生成内容: 活动的内容描述应该根据“触发指令”的关键词来概括生成。
- 如果指令是“请前后桌的同学讨论一下”，生成的活动内容就应该是“小组讨论”或“同桌讨论”。
- 如果指令是“现在给大家5分钟，完成手上的练习”，生成的活动内容可以是“独立练习5分钟”。
- 如果指令是“自己默读一遍课文”，生成的活动内容就是“学生默读”。

4. 添加活动标签：
在原始文本的基础上，使用中文添加活动标签。
当这个活动的主体为学生时，则在角色列中添加“学生”，反之为“老师”，使用中文。
活动标签的两个时间列采用上一句话的终止时间和下一句话的起始时间即可。

# 输出格式
- 你的输出必须是严格的CSV格式，每一条记录占一行。
- 每行必须包含四个部分，并严格用英文逗号分隔：说话人,开始时间,结束时间,"文本内容"。
- **关键要求**：文本内容部分必须用英文双引号 "..." 包裹起来，即使内容本身不包含逗号。
- 不要输出任何解释、标题或其他非CSV格式的文字。
输入示例：
[{{'spk': '老师', 'start_ms': '3900', 'end_ms': '7710', 'text': '这道题的解法不止一种，请大家独立思考三分钟，看看能找到几种。'}}, {{'spk': '老师', 'start_ms': '108280', 'end_ms': '112520', 'text': '好，时间到了。哪位同学想上来展示一下你的方法？'}}, {{'spk': '学生', 'start_ms': '113120', 'end_ms': '114670', 'text': '老师，我想试试。'}}]
输出示例：
[{{'spk': '老师', 'start_ms': '3900', 'end_ms': '7710', 'text': '这道题的解法不止一种，请大家独立思考三分钟，看看能找到几种。'}}, {{'spk': '老师', 'start_ms': '3900', 'end_ms': '108280', 'text': '(独立思考)'}}, {{'spk': '老师', 'start_ms': '108280', 'end_ms': '112520', 'text': '好，时间到了。哪位同学想上来展示一下你的方法？'}}, {{'spk': '学生', 'start_ms': '113120', 'end_ms': '114670', 'text': '老师，我想试试。'}}]

# 下面是你需要处理的内容：
{sentences}
        """
        response = client.chat.completions.create(
            model="deepseek-v3",
            messages=[
                {"role": "system", "content": "你是一位经验丰富的AI教学分析师。你的核心能力是阅读纯对话的课堂实录，并准确地推断出在对话间隙中发生的、未被明确记录的课堂教学活动。"},
                {"role": "user", "content": prompt}
            ],
            temperature=0.5,
        )
        return response.choices[0].message.content

        


if __name__ == '__main__':
      
    # 讯飞api
    APPID = os.environ.get("IFLYTEK_APPID", "")
    SECRET_KEY = os.environ.get("IFLYTEK_SECRET_KEY", "")
    # 阿里云api
    LLM_API_KEY = os.environ.get("DASHSCOPE_API_KEY", "")

    VIDEO_FILE_PATH = r"C:\Users\19947\Desktop\AI课堂教学评价系统相关材料\视频材料\test.mp4"
   
    # #（测试用）可选截取时长（秒）
    # DURATION_SECONDS = 600
    # audio_processor = audio_to_data(APPID, SECRET_KEY, VIDEO_FILE_PATH, LLM_API_KEY, DURATION_SECONDS)
    # processed_result = audio_processor.process_audio_file()
    
    # （正式用）
    audio_processor = audio_to_data(APPID, SECRET_KEY, VIDEO_FILE_PATH, LLM_API_KEY)
    processed_result = audio_processor.process_audio_file()
    print("#################",processed_result)
    # print("5_result",processed_result[0])
    print("cv_output_path:",processed_result[1])  # 5_result\test_processed_sentences.csv
    print("csv_file",processed_result[2])  # 5_result\test_processed_cv.json
    print("nlp_json",processed_result[3])