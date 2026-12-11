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
from moviepy import VideoFileClip

# 讯飞语音识别API配置
lfasr_host = 'https://raasr.xfyun.cn/v2/api'
api_upload = '/upload'
api_get_result = '/getResult'

class audio_to_data():   
    
    def __init__(self, appid, secret_key, upload_file_path, llm_api):
        self.appid = appid
        self.secret_key = secret_key
        self.client = Client()
        self.upload_file_path = upload_file_path
        self.llm_api = llm_api
        
    def movie_to_audio(self, mp4_file, wav_file):
        """
        使用 MoviePy 将 MP4 文件转换为 WAV 文件。
        :param mp4_file: 输入的 MP4 文件路径
        :param wav_file: 输出的 WAV 文件路径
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
        self.movie_to_audio(self.upload_file_path, wav_file_path)
                
        # 更新upload_file_path为转换后的音频文件路径
        self.upload_file_path = wav_file_path
        # print(f"音频文件准备就绪: {self.upload_file_path}")
        
        time.sleep(60)
        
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
    
        print("\n--- 原始返回结果 ---")
        print(result)
    
        # 保存处理结果
        if result['content']['orderInfo']['status'] == -1:
            self.save_processed_result(result)
        
            # 自动生成句子级别CSV
            base_name = os.path.basename(self.upload_file_path)
            file_name_without_ext = os.path.splitext(base_name)[0]
            json_path = os.path.join("result", f"{file_name_without_ext}_processed.json")
            a = self.json_to_sentences_csv(json_path)
            return result, a
        else:
            print("任务未成功完成或已失败，不保存处理结果。")
            return result
    

    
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
                rt_list = segment.get('json_1best', {}).get('st', {}).get('rt', [])

                if rt_list:
                    ws_list = rt_list[0].get('ws', [])
                    para_text = "".join([word.get('cw', [{}])[0].get('w', '') for word in ws_list])
                    word_details = [{
                        "text": word.get('cw', [{}])[0].get('w', ''),
                        "start_ms": para_start_time + int(word.get('wb', 0)),
                        "end_ms": para_start_time + int(word.get('we', 0)),
                        "spk": speaker_id
                    } for word in ws_list]

                    all_detailed_paragraphs.append({
                        "paragraph_text": para_text,
                        "words": word_details,
                        "spk": speaker_id
                    })

            # json格式保存
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(all_detailed_paragraphs, f, ensure_ascii=False, indent=4)
            # print(f"处理后的结果已成功保存到: {output_path}")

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

    def json_to_sentences_csv(self, json_file_path, output_csv_path=None):
        """
        直接将JSON文件转换为句子级别的CSV文件
    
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
                # print(f"角色识别完成: {spk_map}")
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
                    for word in paragraph['words']:
                        mapped_spk = spk_map.get(word.get('spk'), '未知')
                        start_ms = word['start_ms']
                        end_ms = word['end_ms']
                        word_text = word['text']
                    
                        # 如果是新的说话人或者当前句子为空，开始新句子
                        if current_sentence['spk'] != mapped_spk or current_sentence['spk'] is None:
                            # 如果当前句子不为空，保存它
                            if current_sentence['text'].strip():
                                sentences.append(current_sentence.copy())
                        
                            # 开始新句子
                            current_sentence = {
                                'spk': mapped_spk,
                                'start_ms': start_ms,
                                'end_ms': end_ms,
                                'text': word_text
                            }
                        else:
                            # 同一说话人，继续当前句子
                            current_sentence['text'] += word_text
                            current_sentence['end_ms'] = end_ms
                    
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
        
            # 处理最后一个句子（如果没有以标点结束）
            if current_sentence['text'].strip():
                sentences.append(current_sentence)

            # LLM批量过滤优化
            sentences = self.batch_llm_filter(sentences)
        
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

    def batch_llm_filter(self, sentences, batch_size=100):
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
        client = OpenAI(
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            api_key=self.llm_api,
        )
        prompt = f"""
你的任务是利用上下文信息修复从课堂录音转文本的CSV表格中的识别噪声。请仔细阅读以下CSV表格内容，并按照给定的步骤进行修复：

输入格式：每行为CSV格式：说话人,开始时间,结束时间,"文本内容"
输出格式：请保持完全相同的CSV格式，每行格式为：说话人,开始时间,结束时间,"修复后的文本内容"

识别噪声定义如下：
- 内容错误：被错误识别的词语，特别是那些听起来相似但意义不符的词，以及被严重误判的与上下文毫不相关的词。
- 缺失内容：结果中遗漏的单词、短语或整个句子。
- 多余内容：由背景噪音、口误或识别错误产生的无意义词汇（如'噢没'、'嗯嗯嗯'）和不必要的重复词语。
- 说话人错误：错误地分配给了相应的角色（老师或学生）。

修复步骤如下：
1. 通读整个文本内容，了解整体的课程主题和上下文逻辑。
2. 逐行检查文本，识别出上述定义的识别噪声。
3. 对于内容错误，分析前后文逻辑，并尝试衔接上下文。
4. 对于缺失内容，分析前后文逻辑，尝试修复缺失部分，使上下文逻辑连贯。
5. 对于多余内容，结合上下文尝试删除（该部分需谨慎判断）。
6. 对于说话人错误，根据上下文语境进行修正角色（该部分需谨慎判断）。
7. 再次检查修复后的文本，确保整体逻辑连贯、语义清晰。

重要要求：
- 你的修改需谨慎，不要随意删除原意，不允许随意修改原意。
- 当出现整行内容都需要删除时，时间和角色信息也不需要输出。
- 必须保持CSV格式不变。
- 只输出修复后的CSV内容，不要添加任何解释或其他文字。

下面是你需要处理的CSV数据：
{text}
        """
        response = client.chat.completions.create(
            model="deepseek-v3",
            messages=[
                {"role": "system", "content": "你是一个专业的文本修复助手，你的任务是修复文本中的错误。"},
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

    # 可以选择提供视频文件路径
    VIDEO_FILE_PATH = r"C:\Users\Administrator\Desktop\test.mp4"

    audio_processor = audio_to_data(APPID, SECRET_KEY, VIDEO_FILE_PATH, LLM_API_KEY)
    processed_result,output_csv = audio_processor.process_audio_file()
    print("########",output_csv)

    # 句子级别CSV转换完成！文件已保存到: result\20250730184852_课堂视频_processed_sentences.csv