from flask import Flask, request, jsonify,render_template, send_from_directory, render_template_string,send_file
from flask_cors import CORS
import os
import cv2
from datetime import datetime
import json
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Polygon
import matplotlib.font_manager as fm
from matplotlib.patches import FancyBboxPatch
from datetime import datetime
import io
import csv
import chardet
import datetime
from threading import Lock
import threading
import queue
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.json.ensure_ascii = False


# === 全局队列与任务管理 ===
analysis_queue = queue.Queue()  # 创建一个线程安全的队列对象
tasks = {}  # 存储所有任务 {video_id: task_info}
task_lock = threading.Lock()  # 线程安全锁
# 全局变量：内存中的任务历史（启动时从文件加载）
task_history = {}



UPLOAD_FOLDER = 'uploads'  # 提前指定的本地路径
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

zhenghe = '整合结果'
os.makedirs(zhenghe, exist_ok=True)

THUMBNAIL_FOLDER = 'thumbnails'  # 封面目录
os.makedirs(THUMBNAIL_FOLDER, exist_ok=True)

# 新增CSV结果存储目录（用于缓存）
app.config['CSV_FOLDER'] = './csv_results/'
os.makedirs(app.config['CSV_FOLDER'], exist_ok=True)  # 创建CSV目录


app.config['CSV_SPEAK'] = './csv_CV_result/'
os.makedirs(app.config['CSV_SPEAK'], exist_ok=True)  # 创建CSV目录


app.config['nlp_json'] = './nlp_json/'
os.makedirs(app.config['nlp_json'], exist_ok=True)  # 创建json目录


app.config['zhenghe'] = zhenghe
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['THUMBNAIL_FOLDER'] = THUMBNAIL_FOLDER
CORS(app)

ALLOWED_VIDEO = {'mp4', 'mov', 'webm', 'avi'}  # 允许的视频格式


HISTORY_FILE = os.path.join(app.config['zhenghe'], 'data/task_history.json')


def load_task_history():
    """启动时从文件加载历史任务数据"""
    global task_history
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, 'r', encoding='utf-8') as f:
                task_history = json.load(f)
            print(f"✅ 已加载 {len(task_history)} 条历史任务记录")
        except Exception as e:
            print(f"❌ 读取历史任务失败: {e}")
            task_history = {}
    else:
        task_history = {}


def save_task_history():
    """将 task_history 持久化到文件"""
    try:
        print(f"💾 正在保存 task_history 到: {HISTORY_FILE}")
        with open(HISTORY_FILE, 'w', encoding='utf-8') as f:
            json.dump(task_history, f, ensure_ascii=False, indent=2)
        print(f"✅ 成功保存 {len(task_history)} 条记录到 {HISTORY_FILE}")
    except Exception as e:
        print(f"❌ 保存 task_history 失败: {e}")
        import traceback
        traceback.print_exc()


# 检查文件格式是否允许
def allowed_file(filename):
    return '.' in filename and \
        filename.rsplit('.', 1)[1].lower() in ALLOWED_VIDEO
# 生成视频封面（取第一帧）
def generate_thumbnail(video_path, thumbnail_path):
    cap = cv2.VideoCapture(video_path)
    ret, frame = cap.read()  # 读取第一帧
    if ret:
        cv2.imwrite(thumbnail_path, frame)  # 保存为图片
    cap.release()


# 用户登录 注册
# 模拟数据库中的用户信息（实际项目中会使用真实数据库）
# curl -X POST http://localhost:5000/api/login -H "Content-Type: application/json" -d "{\"username\": \"user1\", \"password\": \"123456\"}"
import hashlib
from functools import wraps
from datetime import datetime
USER_DATA_FILE = "./user_data/users.json"  # 用户数据存储文件路径

def init_user_file():
    """初始化用户数据文件（不存在则创建空字典）"""
    if not os.path.exists(USER_DATA_FILE):
        with open(USER_DATA_FILE, 'w', encoding='utf-8') as f:
            json.dump({}, f, ensure_ascii=False, indent=2)
def load_users():
    init_user_file()
    try:
        with open(USER_DATA_FILE, 'r', encoding='utf-8') as f:
            users = json.load(f)
        # 新增日志：打印所有用户名，确认是否包含"user"
        print(f"✅ 读取到的用户列表：{list(users.keys())}")
        return users
    except json.JSONDecodeError:
        print("⚠️ 用户数据文件损坏，返回空列表")
        return {}
    except FileNotFoundError:
        print(f"⚠️ 未找到用户数据文件：{USER_DATA_FILE}")  # 新增：提示文件不存在
        return {}
def save_users(users):
    """将用户数据保存到JSON文件"""
    try:
        with open(USER_DATA_FILE, 'w', encoding='utf-8') as f:
            json.dump(users, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print(f"❌ 保存用户数据失败：{str(e)}")
        return False


def init_super_admin(super_admin_username="super_admin", super_admin_password="Super@123"):
    """初始化超级管理员（仅首次调用）"""
    users = load_users()
    if super_admin_username in users:
        print(f"⚠️ 超级管理员 {super_admin_username} 已存在")
        return False

    hashed_pwd = hashlib.sha256(super_admin_password.encode()).hexdigest()
    users[super_admin_username] = {
        "password": hashed_pwd,
        "role": "super_admin",  # 超级管理员身份
        "registered_at": datetime.now().isoformat(),
        "profile": {"name": "超级管理员", "school": "系统默认"},
        "password_updated_at": datetime.now().isoformat()
    }
    if save_users(users):
        print(f"✅ 超级管理员初始化成功（账号：{super_admin_username}，密码：{super_admin_password}）")
        return True
    return False
# 首次启动初始化超级管理员（注释掉表示不自动创建）
# init_super_admin()
# 原有的require_role装饰器完全兼容多角色组合，例如：
# @require_role(["super_admin"])  # 仅超级管理员可访问
# @require_role(["super_admin", "admin"])  # 超级/普通管理员可访问
# @require_role(["super_admin", "admin", "user"])  # 所有登录用户可访问

# ---------------------- 身份校验装饰器 ----------------------
from functools import wraps


def require_role(allowed_roles):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            token = request.headers.get("Authorization")
            print(f"📌 接收到的token：{token}")

            if not token or not token.startswith("token_"):
                print("❌ token不存在或格式错误")
                return jsonify({"code": 401, "message": "未授权访问，请先登录"}), 401

            # ---------------------- 修复token解析逻辑 ----------------------
            try:
                # 正确做法：用切片移除固定前缀"token_"（长度为6）
                token_without_prefix = token[6:]  # 替换lstrip("token_")
                # 按最后一个下划线分割，得到用户名和时间戳
                username_part, timestamp_part = token_without_prefix.rsplit("_", 1)
                username = username_part
                print(f"📌 从token解析出的用户名：{username}")  # 现在会正确输出"testuser01"
            except (ValueError, IndexError):
                print("❌ token格式错误，无法提取用户名")
                return jsonify({"code": 401, "message": "无效的token格式"}), 401
            # -----------------------------------------------------------------

            # 验证用户存在性
            users = load_users()
            print(f"📌 装饰器中load_users读取到的用户列表：{list(users.keys())}")
            print(f"📌 尝试查找的用户名：{username}")

            user = users.get(username)
            if not user:
                print(f"❌ 装饰器判定用户不存在：{username}")
                return jsonify({"code": 401, "message": "用户不存在，token已失效"}), 401

            # 验证角色权限
            user_role = user.get("role", "user")
            if user_role not in allowed_roles:
                print(f"❌ 角色权限不足：{user_role} 不在 {allowed_roles} 中")
                return jsonify({"code": 403, "message": f"权限不足，仅允许{allowed_roles}角色访问"}), 403

            # 权限通过，调用接口函数
            print(f"✅ 装饰器校验通过：{username}（{user_role}）")
            return f(username, user_role, *args, **kwargs)

        return wrapper

    return decorator




# 注册
@app.route('/api/register', methods=['POST'])
def register():
    """
    用户注册接口
    请求体：{"username": "testuser", "password": "testpass123"}
    """
    data = request.json or {}
    username = data.get("username")
    password = data.get("password")

    # 1. 参数校验
    if not username or not password:
        return jsonify({"code": 400, "message": "用户名和密码不能为空"}), 400
    if len(username) < 3:
        return jsonify({"code": 400, "message": "用户名长度不能少于3位"}), 400
    if len(password) < 6:
        return jsonify({"code": 400, "message": "密码长度不能少于6位"}), 400

    # 2. 检查用户是否已存在
    users = load_users()
    if username in users:
        return jsonify({"code": 400, "message": "用户名已存在"}), 400

    # 3. 加密密码并保存用户（默认普通用户身份）
    hashed_pwd = hashlib.sha256(password.encode()).hexdigest()
    users[username] = {
        "password": hashed_pwd,
        "role": "user",  # 普通用户
        "registered_at": datetime.now().isoformat(),
        "profile": {},
        "password_updated_at": datetime.now().isoformat()
    }

    # 4. 保存数据
    if save_users(users):
        return jsonify({"code": 200, "message": "注册成功，请登录"}), 200
    return jsonify({"code": 500, "message": "注册失败，服务器错误"}), 500


# 登录
@app.route('/api/login', methods=['POST'])
def login():
    """
    用户登录接口
    请求体：{"username": "testuser", "password": "testpass123"}
    """
    data = request.json or {}
    username = data.get("username")
    password = data.get("password")

    # 1. 参数校验
    if not username or not password:
        return jsonify({"code": 400, "message": "用户名和密码不能为空"}), 400

    # 2. 验证用户存在性
    users = load_users()
    user = users.get(username)
    if not user:
        return jsonify({"code": 401, "message": "用户名不存在"}), 401

    # 3. 验证密码
    hashed_pwd = hashlib.sha256(password.encode()).hexdigest()
    if hashed_pwd != user["password"]:
        return jsonify({"code": 401, "message": "密码错误"}), 401

    # 4. 生成token并返回用户信息（含身份）
    token = f"token_{username}_{datetime.now().timestamp()}"
    return jsonify({
        "code": 200,
        "message": "登录成功",
        "token": token,
        "userInfo": {
            "username": username,
            "role": user.get("role", "user"),  # 返回身份
            "registered_at": user["registered_at"],
            "profile": user.get("profile", {})
        }
    }), 200


# 编辑个人信息
@app.route('/api/edit-profile', methods=['POST'])
@require_role(["super_admin", "admin", "user"])
def edit_profile(current_username, current_role):
    data = request.json or {}
    target_username = data.get("username")

    # 权限控制核心逻辑
    users = load_users()
    target_user_role = users.get(target_username, {}).get("role", "user")  # 目标用户角色

    # 规则1：普通用户只能改自己
    if current_role == "user" and target_username != current_username:
        return jsonify({"code": 403, "message": "权限不足，仅能修改自己的资料"}), 403
    # 规则2：普通管理员不能改超级管理员/其他普通管理员
    if current_role == "admin" and target_user_role in ["super_admin", "admin"]:
        return jsonify({"code": 403, "message": "权限不足，仅能修改普通用户资料"}), 403
    # 规则3：超级管理员可改所有
    if current_role == "super_admin":
        pass  # 无限制

    # 以下为原有资料校验和保存逻辑（完全不变）
    if target_username not in users:
        return jsonify({"code": 404, "message": "用户不存在"}), 404

    valid_genders = ["男", "女"]
    valid_edu_levels = ["小学", "初中", "高中", "中职"]
    valid_grades = [
        "一年级", "二年级", "三年级", "四年级", "五年级", "六年级",
        "初一年级", "初二年级", "初三年级",
        "高一年级", "高二年级", "高三年级"
    ]
    valid_statuses = ["在职", "职前"]
    valid_titles = ["三级", "二级", "一级", "高级", "正高级", "无"]
    valid_honors = [
        "特级教师", "省级骨干教师", "市级或区县级骨干教师",
        "镇级或乡级骨干教师", "校级骨干教师", "以上都不是"
    ]

    if not data.get("name"):
        return jsonify({"code": 400, "message": "姓名不能为空"}), 400
    if data.get("gender") not in valid_genders:
        return jsonify({"code": 400, "message": "性别必须是'男'或'女'"}), 400
    if not data.get("school"):
        return jsonify({"code": 400, "message": "学校不能为空"}), 400
    if data.get("education_level") not in valid_edu_levels:
        return jsonify({"code": 400, "message": "学段必须是'小学'、'初中'、'高中'或'中职'"}), 400
    if data.get("grade") not in valid_grades:
        return jsonify({"code": 400, "message": "年级选择不正确"}), 400
    if data.get("status") not in valid_statuses:
        return jsonify({"code": 400, "message": "身份状态必须是'在职'或'职前'"}), 400
    if data.get('region') is None:
        return jsonify({"code": 400, "message": "请输入地区"}), 400
    # data["region"] = None
    profile = {
        "name": data["name"],
        "gender": data["gender"],
        "school": data["school"],
        "education_level": data["education_level"],
        "grade": data["grade"],
        "status": data["status"],
        "region": data["region"]
    }


    if "age" in data:
        try:
            age = int(data["age"])
            if 21 <= age <= 60:
                profile["age"] = age
            else:
                return jsonify({"code": 400, "message": "年龄必须在21-60之间"}), 400
        except ValueError:
            return jsonify({"code": 400, "message": "年龄必须是数字"}), 400
    if "teaching_years" in data:
        try:
            years = int(data["teaching_years"])
            if 0 <= years <= 40:
                profile["teaching_years"] = years
            else:
                return jsonify({"code": 400, "message": "教龄必须在0-40之间"}), 400
        except ValueError:
            return jsonify({"code": 400, "message": "教龄必须是数字"}), 400
    if data.get("title") in valid_titles:
        profile["title"] = data["title"]
    else:
        return jsonify({"code": 400, "message": "职称选择不正确"}), 400
    if data.get("honor") in valid_honors:
        profile["honor"] = data["honor"]
    else:
        return jsonify({"code": 400, "message": "称号选择不正确"}), 400

    users[target_username]["profile"] = profile
    users[target_username]["updated_at"] = datetime.now().isoformat()
    if save_users(users):
        return jsonify({
            "code": 200,
            "message": "资料更新成功",
            "profile": profile
        }), 200
    return jsonify({"code": 500, "message": "资料更新失败，服务器错误"}), 500


# 个人信息查看
@app.route('/api/getUserInfo', methods=['GET'])
@require_role(["super_admin", "admin", "user"])  # 仅登录用户可访问（与编辑接口权限一致）
def getUserInfo(current_username, current_role):
    """
    查看当前登录用户的个人信息
    无需请求参数，通过Authorization token识别用户身份
    """
    try:
        # 1. 加载用户列表
        users = load_users()

        # 2. 验证当前用户是否存在（理论上装饰器已校验，此处为双重保险）
        if current_username not in users:
            return jsonify({
                "code": 404,
                "message": "失败",
                "error": "当前用户不存在或已被删除"
            }), 404

        # 3. 获取当前用户的完整信息（过滤敏感字段，如密码）
        current_user = users[current_username]

        # 构造返回数据（只返回非敏感信息）
        user_info = {
            "username": current_username,  # 登录用户名
            "role": current_user.get("role", "user"),  # 用户角色
            "profile": current_user.get("profile", {}),  # 个人资料（与编辑接口的profile结构一致）
            "created_at": current_user.get("created_at", ""),  # 账号创建时间（若有）
            "updated_at": current_user.get("updated_at", "")  # 资料最后更新时间（若有）
            # 注意：不返回password等敏感字段
        }
        # 4. 返回成功响应
        return jsonify({
            "code": 200,
            "message": "成功",
            "data": user_info
        }), 200

    except Exception as e:
        # 捕获意外错误（如文件读取失败）
        return jsonify({
            "code": 500,
            "message": "失败",
            "error": f"服务器错误：{str(e)}"
        }), 500


# 修改密码
@app.route('/api/change-password', methods=['POST'])
@require_role(["super_admin", "admin", "user"])
def change_password(current_username, current_role):
    data = request.json or {}
    target_username = data.get("username")
    old_pwd = data.get("old_password")
    new_pwd = data.get("new_password")
    confirm_pwd = data.get("confirm_password")

    # 权限控制（同编辑资料）
    users = load_users()
    target_user_role = users.get(target_username, {}).get("role", "user")
    if current_role == "user" and target_username != current_username:
        return jsonify({"code": 403, "message": "权限不足，仅能修改自己的密码"}), 403
    if current_role == "admin" and target_user_role in ["super_admin", "admin"]:
        return jsonify({"code": 403, "message": "权限不足，仅能修改普通用户密码"}), 403

    # 原有参数校验逻辑（不变）
    if not all([target_username, old_pwd, new_pwd, confirm_pwd]):
        return jsonify({"code": 400, "message": "所有密码字段都不能为空"}), 400
    if new_pwd != confirm_pwd:
        return jsonify({"code": 400, "message": "新密码和确认密码不一致"}), 400
    if len(new_pwd) < 6:
        return jsonify({"code": 400, "message": "新密码长度不能少于6位"}), 400
    if old_pwd == new_pwd:
        return jsonify({"code": 400, "message": "新密码不能与旧密码相同"}), 400

    if target_username not in users:
        return jsonify({"code": 404, "message": "用户不存在"}), 404

    user = users[target_username]
    hashed_old_pwd = hashlib.sha256(old_pwd.encode()).hexdigest()
    if hashed_old_pwd != user["password"]:
        return jsonify({"code": 400, "message": "旧密码不正确"}), 400

    hashed_new_pwd = hashlib.sha256(new_pwd.encode()).hexdigest()
    users[target_username]["password"] = hashed_new_pwd
    users[target_username]["password_updated_at"] = datetime.now().isoformat()
    users[target_username]["password_updated_by"] = current_username

    if save_users(users):
        return jsonify({"code": 200, "message": "密码修改成功，请重新登录"}), 200
    return jsonify({"code": 500, "message": "密码修改失败，服务器错误"}), 500


# 3. 新增角色管理接口（超级管理员专属）
@app.route('/api/super-admin/update-role', methods=['POST'])
@require_role(["super_admin"])  # 仅超级管理员可访问
def update_user_role(current_username, current_role):  # 修正参数名，与装饰器保持一致
    """超级管理员修改用户角色（普通管理员/用户）"""
    data = request.json or {}
    target_username = data.get("target_username")
    new_role = data.get("new_role")

    # 参数校验
    if not target_username or new_role not in ["admin", "user"]:
        return jsonify({
            "code": 400,
            "message": "参数错误：target_username不能为空，new_role只能是admin或user"
        }), 400

    # 禁止修改自己的角色（避免失去超级管理员权限）
    if target_username == current_username:  # 使用修正后的参数名
        return jsonify({"code": 400, "message": "禁止修改超级管理员自己的角色"}), 400

    # 验证目标用户存在（关键步骤：打印日志确认读取到的用户）
    users = load_users()
    print(f"当前读取到的用户列表：{list(users.keys())}")  # 新增日志，排查用户是否存在
    print(f"目标用户：{target_username}")  # 打印目标用户名，确认参数正确
    if target_username not in users:
        return jsonify({"code": 404, "message": "目标用户不存在"}), 404

    # 更新角色
    users[target_username]["role"] = new_role
    users[target_username]["role_updated_at"] = datetime.now().isoformat()
    users[target_username]["role_updated_by"] = current_username  # 使用修正后的参数名
    if save_users(users):
        return jsonify({
            "code": 200,
            "message": f"成功将用户 {target_username} 角色修改为 {new_role}"
        }), 200
    return jsonify({"code": 500, "message": "角色修改失败，服务器错误"}), 500


# 新增用户信息查询接口
@app.route('/api/users/query', methods=['GET'])
@require_role(["super_admin", "admin"])  # 仅超级管理员和普通管理员可访问
def query_users(current_username, current_role):
    """
    超级管理员：查看所有管理员（super_admin和admin）信息
    普通管理员：查看所有普通用户（user）信息
    """
    # 1. 读取所有用户数据
    users = load_users()
    if not users:
        return jsonify({
            "code": 200,
            "message": "成功",
            "data": []
        })

    # 2. 根据角色筛选用户
    filtered_users = []
    for username, user_data in users.items():
        user_role = user_data.get("role", "user")

        # 超级管理员：筛选所有管理员（super_admin和admin）
        if current_role == "super_admin" and user_role in ["super_admin", "admin"]:
            filtered_users.append({
                "username": username,
                "role": user_role,
                "registered_at": user_data.get("registered_at", ""),
                "profile": user_data.get("profile", {}),
                "last_updated": user_data.get("password_updated_at", user_data.get("registered_at", ""))
            })

        # 普通管理员：仅筛选普通用户（user）
        elif current_role == "admin" and user_role == "user":
            filtered_users.append({
                "username": username,
                "role": user_role,
                "registered_at": user_data.get("registered_at", ""),
                "profile": user_data.get("profile", {}),
                "last_updated": user_data.get("password_updated_at", user_data.get("registered_at", ""))
            })

    # 3. 按注册时间排序（最新的在前）
    filtered_users.sort(
        key=lambda x: x["registered_at"],
        reverse=True
    )

    # 4. 返回结果
    return jsonify({
        "code": 200,
        "message": "成功",
        "data": {
            "total": len(filtered_users),
            "users": filtered_users
        },
        "current_role": current_role  # 便于前端展示当前身份
    })




# 一、暂存
# curl -X POST "http://localhost:5000/api/upload" ^
#   -H "Content-Type: multipart/form-data" ^
#   -F "video=@C:\Users\19947\Desktop\AI课堂教学评价系统相关材料\视频材料\test.mp4" ^
#   -F "courseName=高等数学" ^
#   -F "school=XX大学" ^
#   -F "educationStage=高等教育" ^
#   -F "grade=大一" ^
#   -F "teachingAge=10" ^
#   -F "title=副教授" ^
#   -F "teachingTime=2025-08-20 10:00" ^
#   -F "teacherName=张老师" ^
#   -F "region=北京市" ^
#   -F "courseType=理论课" ^
#   -F "className=计算机1班" ^
#   -F "teacherAge=35" ^
#   -F "teacherTitle=骨干教师" ^
#   -F "courseScore=92"
# curl -X POST "http://localhost:5000/api/upload" -F "video=@C:\Users\19947\Desktop\AI课堂教学评价系统相关材料\视频材料\test.mp4"  -F "courseName=高等数学"  -F "teacherName=张老师"  -F "teachingTime=2025-07-29 上午"  -F "uploadTime=2025-07-29 10:15:23"  -F "courseScore=5"  -F "courseType=必修"  -F "school=XX大学"  -F "grade=大一"  -F "teachingBuilding=主教楼"  -F "class=计算机1班"  -F "classroom=101"  -F "operation=正常授课"
@app.route('/api/upload', methods=['POST'])
@require_role(["super_admin", "admin", "user"])  # 所有登录用户可上传
def upload(current_username, current_role):
    # 检查是否有视频文件
    if 'video' not in request.files:
        return jsonify({
            'code': 400,
            'message': "失败",
            'error': '未上传视频文件'
        })
    video_file = request.files['video']

    # 验证文件格式
    if not (video_file and allowed_file(video_file.filename)):
        return jsonify({
            'code': 400,
            'message': "失败",
            'error': '不支持的文件格式，仅允许：mp4, mov, webm, avi'
        })

    # 生成时间戳作为videoId和文件名前缀
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    original_filename = secure_filename(video_file.filename)
    saved_filename = f"{timestamp}_{original_filename}"

    # 构建视频信息（按新参数更新）
    video_info = {
        "uploader": current_username,  # 新增：记录上传者用户名（关键！用于后续筛选）
        'courseName': request.form.get('courseName', ''),          # 课程名称
        'school': request.form.get('school', ''),                  # 学校
        'educationStage': request.form.get('educationStage', ''),  # 学段
        'grade': request.form.get('grade', ''),                    # 年级
        'teachingAge': request.form.get('teachingAge', ''),        # 教龄
        'title': request.form.get('title', ''),                    # 职称
        'teachingTime': request.form.get('teachingTime', ''),      # 授课时间
        'teacherName': request.form.get('teacherName', ''),        # 教师名称
        'region': request.form.get('region', ''),                  # 地区
        'courseType': request.form.get('courseType', ''),          # 课型
        'className': request.form.get('className', ''),            # 班级（避免关键字冲突）
        'teacherAge': request.form.get('teacherAge', ''),          # 教师年龄
        'teacherTitle': request.form.get('teacherTitle', ''),      # 教师称号
        'courseScore': request.form.get('courseScore', ''),        # 课堂得分
        'filename': saved_filename,                                 # 保存完整文件名
        'teaching_build':request.form.get('teaching_build', ''),   # 教学楼
        'ClassRoom':request.form.get('ClassRoom', ''),      # 教室
    }

    # 保存视频文件
    video_path = os.path.join(app.config['UPLOAD_FOLDER'], saved_filename)
    video_file.save(video_path)

    # 生成缩略图
    thumbnail_filename = f"{timestamp}_thumbnail.jpg"
    thumbnail_path = os.path.join(app.config['THUMBNAIL_FOLDER'], thumbnail_filename)
    generate_thumbnail(video_path, thumbnail_path)  # 假设该函数已实现

    # 保存视频信息到JSON文件
    video_info['thumbnailUrl'] = f'/api/thumbnails/{thumbnail_filename}'
    info_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{timestamp}_info.json")
    with open(info_path, 'w', encoding='utf-8') as f:
        json.dump(video_info, f, ensure_ascii=False, indent=2)

    # 构建任务历史记录（同步更新字段）
    video_id = timestamp
    task_history[video_id] = {
        "videoId": video_id,
        "filename": saved_filename,
        "uploader": current_username,  # 新增：记录上传者用户名（关键！用于后续筛选）
        "courseName": video_info['courseName'],
        "teacherName": video_info['teacherName'],
        "teachingAge": video_info['teachingAge'],
        "teacherAge": video_info['teacherAge'],
        "teacherTitle": video_info['teacherTitle'],
        "courseScore": video_info['courseScore'],
        "title": video_info['title'],
        "school": video_info['school'],
        "educationStage": video_info['educationStage'],  # 新增学段
        "grade": video_info['grade'],
        "className": video_info['className'],            # 原class改为className
        "teachingTime": video_info['teachingTime'],
        "region": video_info['region'],                  # 新增地区
        "courseType": video_info['courseType'],
        "status": "saved",                 # 暂存状态
        "createdAt": datetime.now().isoformat(),
        "startedAt": None,
        "completedAt": None,
        "error": None,
        "thumbnailUrl":f'/api/thumbnails/{thumbnail_filename}',
        "teaching_build": video_info['teaching_build'],  # 教学楼
        "ClassRoom": video_info['ClassRoom'],

    }
    save_task_history()  # 持久化任务记录

    # 返回更新后的响应
    return jsonify({
        'code': 200,
        'message': "成功",
        'dataMap': {
            'videoId': video_id,
            'filename': saved_filename,
            'thumbnailUrl': f'/api/thumbnails/{thumbnail_filename}',  # 需与缩略图路由匹配
            'videoInfo': video_info
        }
    })



# 视频上传分析
# curl -X POST "http://localhost:5000/api/upload-video" ^
#   -H "Content-Type: multipart/form-data" ^
#   -F "video=@C:\Users\19947\Desktop\AI课堂教学评价系统相关材料\视频材料\test.mp4" ^
#   -F "courseName=高等数学" ^
#   -F "school=XX大学" ^
#   -F "educationStage=高等教育" ^
#   -F "grade=大一" ^
#   -F "teachingAge=10" ^
#   -F "title=副教授" ^
#   -F "teachingTime=2025-08-20 10:00" ^
#   -F "teacherName=张老师" ^
#   -F "region=北京市" ^
#   -F "courseType=理论课" ^
#   -F "className=计算机1班" ^
#   -F "teacherAge=35" ^
#   -F "teacherTitle=骨干教师" ^
#   -F "courseScore=92"
@app.route('/api/upload-video', methods=['POST'])
@require_role(["super_admin", "admin", "user"])  # 所有登录用户可上传
def upload_video(current_username, current_role):
    """
    视频上传接口：保存视频文件及完整基础信息到JSON文件
    """
    current_time = datetime.now()
    time_str1 = current_time.strftime("%Y-%m-%d %H:%M:%S")
    iso_time = current_time.isoformat()  # 用于 task_history 的标准时间格式

    if 'video' not in request.files:
        return jsonify({
            'code': 400,
            'message': '失败',
            'error': '未上传视频文件'
        })
    video_file = request.files['video']

    # 验证文件格式
    if not (video_file and allowed_file(video_file.filename)):
        return jsonify({
            'code': 400,
            'message': '失败',
            'error': '不支持的文件格式，仅允许：mp4, mov, webm, avi'
        })

    # 生成唯一标识符（时间戳）
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    original_filename = secure_filename(video_file.filename)
    saved_filename = f"{timestamp}_{original_filename}"

    # 构建完整的视频信息（包含所有上传的基础信息）
    video_info = {
        # 基础信息
        "uploader": current_username,  # 新增：记录上传者用户名（关键！用于后续筛选）
        'courseName': request.form.get('courseName', ''),  # 课程名称
        'school': request.form.get('school', ''),  # 学校
        'educationStage': request.form.get('educationStage', ''),  # 学段
        'grade': request.form.get('grade', ''),  # 年级
        'teachingAge': request.form.get('teachingAge', ''),  # 教龄
        'title': request.form.get('title', ''),  # 职称
        'teachingTime': request.form.get('teachingTime', ''),  # 授课时间
        'teacherName': request.form.get('teacherName', ''),  # 教师名称
        'region': request.form.get('region', ''),  # 地区
        'courseType': request.form.get('courseType', ''),  # 课型
        'className': request.form.get('className', ''),  # 班级
        'teacherAge': request.form.get('teacherAge', ''),  # 教师年龄
        'teacherTitle': request.form.get('teacherTitle', ''),  # 教师称号
        'courseScore': request.form.get('courseScore', ''),  # 课堂得分
        'teaching_build': request.form.get('teaching_build', ''),  # 教学楼
        'ClassRoom': request.form.get('ClassRoom', ''),  # 教室

        # 系统信息
        'filename': saved_filename,  # 保存的文件名
        'originalFilename': original_filename,  # 原始文件名
        'videoId': timestamp,  # 视频唯一ID
        'uploadTime': time_str1,  # 上传时间
        'uploadTimestamp': iso_time  # 标准格式时间戳
    }

    # 保存视频文件
    video_path = os.path.join(app.config['UPLOAD_FOLDER'], saved_filename)
    video_file.save(video_path)

    # 生成缩略图
    thumbnail_filename = f"{timestamp}_thumbnail.jpg"
    thumbnail_path = os.path.join(app.config['THUMBNAIL_FOLDER'], thumbnail_filename)
    generate_thumbnail(video_path, thumbnail_path)  # 假设该函数已实现

    # 保存完整视频信息到JSON文件（关键修改：确保所有基础信息都被保存）
    video_info['thumbnailUrl'] = f'/api/thumbnails/{thumbnail_filename}'
    info_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{timestamp}_info.json")
    try:
        with open(info_path, 'w', encoding='utf-8') as f:
            json.dump(video_info, f, ensure_ascii=False, indent=2)
        print(f"✅ 视频基础信息已保存到: {info_path}")
    except Exception as e:
        print(f"⚠️ 保存视频信息JSON失败: {str(e)}")
        return jsonify({
            'code': 500,
            'message': '失败',
            'error': f'保存视频信息失败: {str(e)}'
        })

    video_id = timestamp

    # === 添加到任务队列 ===
    new_task = {
        'video_id': video_id,
        'filename': saved_filename,
        'original_filename': original_filename,
        'upload_time': time_str1,
        'status': '排队中',
        'video_info': video_info,  # 包含完整信息
        'thumbnail_url': f'/api/thumbnails/{thumbnail_filename}',
        'result': None
    }

    with task_lock:
        tasks[video_id] = new_task

    # 初始化 task_history 并保存
    task_history[video_id] = {
        "videoId": video_id,
        "filename": saved_filename,
        "uploader": current_username,  # 新增：记录上传者用户名（关键！用于后续筛选）
        "courseName": video_info['courseName'],
        "teacherName": video_info['teacherName'],
        "teachingAge": video_info['teachingAge'],
        "teacherAge": video_info['teacherAge'],
        "teacherTitle": video_info['teacherTitle'],
        "courseScore": video_info['courseScore'],
        "title": video_info['title'],
        "school": video_info['school'],
        "educationStage": video_info['educationStage'],
        "grade": video_info['grade'],
        "className": video_info['className'],
        "teachingTime": video_info['teachingTime'],
        "region": video_info['region'],
        "courseType": video_info['courseType'],
        "status": "saved",  # 暂存状态
        "createdAt": datetime.now().isoformat(),
        "startedAt": None,
        "completedAt": None,
        "error": None,
        "thumbnailUrl": f'/api/thumbnails/{thumbnail_filename}',
        "teaching_build": video_info['teaching_build'],  # 教学楼
        "ClassRoom": video_info['ClassRoom'],  # 教室
    }
    save_task_history()  # 立即持久化保存

    analysis_queue.put(video_id)  # 加入分析队列

    # 返回响应
    return jsonify({
        'code': 200,
        'message': '成功',
        'dataMap': {
            'videoId': video_id,
            'filename': saved_filename,
            'thumbnailUrl': f'/api/thumbnails/{thumbnail_filename}',
            'videoInfo': video_info,  # 返回完整信息
            'uploadTime': time_str1,
            'status': '排队中'
        }
    })


# 获取队列状态
@app.route('/api/queue-status', methods=['GET'])
@require_role(["super_admin", "admin", "user"])  # 仅登录用户可访问
def get_queue_status(current_username, current_role):
    with task_lock:
        # 1. 获取所有任务
        all_tasks = tasks.values()

        # 2. 按角色筛选任务
        if current_role == "user":
            # 普通用户：仅显示自己上传的任务（匹配uploader字段）
            filtered_tasks = [task for task in all_tasks if task.get("uploader") == current_username]
        else:
            # 管理员/超级管理员：显示所有任务
            filtered_tasks = all_tasks

        # 3. 按时间倒序排序
        task_list = sorted(
            filtered_tasks,
            key=lambda x: x['upload_time'],
            reverse=True
        )
        return jsonify({
            'code': 200,
            'message': "成功",
            'data': task_list,
            'current_role': current_role  # 便于前端展示权限
        })


# 历史任务状态及基本信息
@app.route('/api/task-history', methods=['GET'])
@require_role(["super_admin", "admin", "user"])  # 仅登录用户可访问
def get_task_history(current_username, current_role):
    """
  "data": [
    {
      "class": "计算机1班",
      "classroom": "101",
      "completedAt": null,
      "courseName": "高等数学",
      "courseType": "必修",
      "createdAt": "2025-08-20T11:05:30.046027",
      "error": null,
      "filename": "20250820110529_test.mp4",
      "grade": "大一",
      "operation": "正常授课",
      "school": "XX大学",
      "startedAt": null,
      "status": "saved",
      "teacherName": "张老师",
      "teachingTime": "2025-07-29 上午",
      "uploadTime": "2025-07-29 10:15:23",
      "videoId": "20250820110529"
    },
    {
      "class": "计算机1班",
      "classroom": "101",
      "completedAt": null,
      "courseName": "高等数学",
      "courseType": "必修",
      "createdAt": "2025-08-20T10:00:16.347236",
      "error": null,
      "filename": "20250820100016_test.mp4",
      "grade": "大一",
      "operation": "正常授课",
      "school": "XX大学",
      "startedAt": null,
      "status": "saved",
      "teacherName": "张老师",
      "teachingTime": "2025-07-29 上午",
      "uploadTime": "2025-07-29 10:15:23",
      "videoId": "20250820100016"
    },
    {
      "class": "计算机1班",
      "classroom": "101",
      "completedAt": null,
      "courseName": "高等数学",
      "courseType": "必修",
      "createdAt": "2025-08-17T21:19:21.547692",
      "error": null,
      "filename": "20250817211921_test.mp4",
      "grade": "大一",
      "operation": "正常授课",
      "school": "XX大学",
      "startedAt": null,
      "status": "saved",
      "teacherName": "张老师",
      "teachingTime": "2025-07-29 上午",
      "uploadTime": "2025-07-29 10:15:23",
      "videoId": "20250817211921"
    },
    {
      "class": "物理2班",
      "classroom": "101",
      "completedAt": null,
      "courseName": "大学物理实验",
      "courseType": "必修",
      "createdAt": "2025-08-15T22:17:56.560029",
      "error": null,
      "filename": "20250815221756_test.mp4",
      "grade": "大一",
      "operation": "实验演示",
      "school": "XX大学",
      "startedAt": null,
      "status": "saved",
      "teacherName": "王老师",
      "teachingTime": "2025-07-29 上午",
      "updatedAt": "2025-08-15T22:18:13.532612",
      "uploadTime": "2025-07-29 10:15:23",
      "videoId": "20250815221756"
    },
    {
      "class": "计算机1班",
      "classroom": "101",
      "completedAt": null,
      "courseName": "高等数学",
      "courseType": "必修",
      "createdAt": "2025-08-15T22:06:07.719439",
      "error": "程序意外终止，任务未完成",
      "failure_reason": "crash_recovery",
      "filename": "20250815220536_test.mp4",
      "grade": "大一",
      "operation": "正常授课",
      "original_status": "processing",
      "recoveredAt": "2025-08-15T22:11:17.265034",
      "school": "XX大学",
      "startedAt": "2025-08-15T22:06:07.721447",
      "status": "failed",
      "teacherName": "张老师",
      "teachingTime": "2025-07-29 上午",
      "uploadTime": "2025-07-29 10:15:23",
      "videoId": "20250815220536"
    },
    {
      "class": "计算机1班",
      "classroom": "101",
      "completedAt": null,
      "courseName": "高等数学",
      "courseType": "必修",
      "createdAt": "2025-08-15T21:58:48.704779",
      "error": null,
      "filename": "test.mp4",
      "grade": "大一",
      "operation": "正常授课",
      "school": "XX大学",
      "startedAt": null,
      "status": "saved",
      "teacherName": "张老师",
      "teachingTime": "2025-07-29 上午",
      "uploadTime": "2025-07-29 10:15:23",
      "videoId": "20250815215848"
    },
    {
      "class": "计算机1班",
      "classroom": "101",
      "completedAt": "2025-08-15T21:39:47.149317",
      "courseName": "高等数学",
      "courseType": "必修",
      "createdAt": "2025-08-15T21:33:29.483530",
      "error": null,
      "filename": "test.mp4",
      "grade": "大一",
      "operation": "正常授课",
      "school": "XX大学",
      "startedAt": "2025-08-15T21:33:29.540056",
      "status": "completed",
      "teacherName": "张老师",
      "teachingTime": "2025-07-29 上午",
      "uploadTime": "2025-07-29 10:15:23",
      "videoId": "20250815213329"
    },
    {
      "class": "计算机1班",
      "classroom": "101",
      "completedAt": null,
      "courseName": "高等数学",
      "courseType": "必修",
      "createdAt": "2025-08-15T21:28:11.761323",
      "error": "程序意外终止，任务未完成",
      "filename": "test.mp4",
      "grade": "大一",
      "operation": "正常授课",
      "original_status": "processing",
      "recoveredAt": "2025-08-15T21:45:09.260057",
      "school": "XX大学",
      "startedAt": "2025-08-15T21:28:11.817172",
      "status": "failed",
      "teacherName": "张老师",
      "teachingTime": "2025-07-29 上午",
      "uploadTime": "2025-07-29 10:15:23",
      "videoId": "20250815212811",
      "was_processing": true
    },
    {
      "class": "计算机1班",
      "classroom": "101",
      "completedAt": null,
      "courseName": "高等数学",
      "courseType": "必修",
      "createdAt": "2025-08-15T21:09:04.968008",
      "error": "程序意外终止，任务未完成",
      "filename": "test.mp4",
      "grade": "大一",
      "operation": "正常授课",
      "original_status": "queued",
      "recoveredAt": "2025-08-15T21:45:09.260057",
      "school": "XX大学",
      "startedAt": null,
      "status": "failed",
      "teacherName": "张老师",
      "teachingTime": "2025-07-29 上午",
      "uploadTime": "2025-07-29 10:15:23",
      "videoId": "20250815210904",
      "was_processing": true
    },
    {
      "class": "计算机1班",
      "classroom": "101",
      "completedAt": null,
      "courseName": "高等数学",
      "courseType": "必修",
      "createdAt": "2025-08-15T21:08:55.039721",
      "error": "程序意外终止，任务未完成",
      "filename": "test.mp4",
      "grade": "大一",
      "operation": "正常授课",
      "original_status": "processing",
      "recoveredAt": "2025-08-15T21:45:09.260057",
      "school": "XX大学",
      "startedAt": "2025-08-15T21:08:55.099331",
      "status": "failed",
      "teacherName": "张老师",
      "teachingTime": "2025-07-29 上午",
      "uploadTime": "2025-07-29 10:15:23",
      "videoId": "20250815210855",
      "was_processing": true
    },
    {
      "class": "计算机1班",
      "classroom": "101",
      "completedAt": "2025-08-15T21:04:06.315914",
      "courseName": "高等数学",
      "courseType": "必修",
      "createdAt": "2025-08-15T20:57:50.494517",
      "error": null,
      "filename": "test.mp4",
      "grade": "大一",
      "operation": "正常授课",
      "school": "XX大学",
      "startedAt": "2025-08-15T20:57:50.546504",
      "status": "completed",
      "teacherName": "张老师",
      "teachingTime": "2025-07-29 上午",
      "uploadTime": "2025-07-29 10:15:23",
      "videoId": "20250815205750"
    }
  ],
  "success": true,
  "total": 11
}
    """
    try:
        # 1. 获取所有历史任务
        all_history = list(task_history.values())

        # 2. 按角色筛选任务
        if current_role == "user":
            # 普通用户：仅显示自己上传的任务
            filtered_history = [task for task in all_history if task.get("uploader") == current_username]
        else:
            # 管理员/超级管理员：显示所有任务
            filtered_history = all_history

        # 3. 按创建时间倒序排序
        sorted_history = sorted(
            filtered_history,
            key=lambda x: x.get('createdAt', ''),
            reverse=True
        )

        return jsonify({
            'code': 200,
            'message': "成功",
            "dataMap": {'total': len(sorted_history)},
            'data': sorted_history
        })

    except Exception as e:
        return jsonify({
            'code':500,
            'message': "失败",
            'data': 'error',
            'error': str(e)
        })



# 重新分析
@app.route('/api/reanalyze', methods=['POST'])
@require_role(["super_admin", "admin", "user"])  # 仅登录用户可访问
def reanalyze_video(current_username, current_role):
    """重新分析接口：基于持久化历史记录，不依赖内存任务"""
    # 1. 接收请求参数
    data = request.get_json() or {}
    video_id = data.get('videoId')
    if not video_id:
        return jsonify({
            'code': 400,
            'message': '失败',
            'error': '缺少必要参数：videoId'
        })

    with task_lock:
        # 2. 检查历史任务是否存在
        if video_id not in task_history:
            return jsonify({
                'code': 404,
                'message': '失败',
                'error': f'未找到 videoId={video_id} 的历史任务'
            })

        # 3. 检查当前状态是否允许重新分析（仅允许：已完成、失败、暂存）
        history_task = task_history[video_id]
        task_uploader = history_task.get('status', 'unknown')
        # 普通用户只能重新分析自己的任务；管理员可分析所有
        if current_role == "user" and task_uploader != current_username:
            return jsonify({
                'code': 403,
                'message': '失败',
                'error': '权限不足：仅任务上传者或管理员可发起重新分析'
            })

        # 4. 检查当前状态是否允许重新分析（仅允许：已完成、失败、暂存）
        current_status = history_task.get('status', 'unknown')
        allowed_status = ['completed', 'failed', 'saved']  # 允许重新分析的状态
        if current_status not in allowed_status:
            return jsonify({
                'code': 400,
                'message': '失败',
                'error': f'当前状态「{current_status}」不允许重新分析，仅支持{allowed_status}状态'
            })

        # 4. 检查视频文件是否存在（避免分析已删除的文件）
        saved_filename = history_task.get('filename')
        if not saved_filename:
            return jsonify({
                'code': 400,
                'message': '失败',
                'error': '历史任务中未记录视频文件名'
            })
        video_path = os.path.join(app.config['UPLOAD_FOLDER'], saved_filename)
        if not os.path.exists(video_path):
            return jsonify({
                'code': 404,
                'message': '失败',
                'error': f'视频文件不存在：{saved_filename}（可能已被删除）'
            })

        # 5. 检查基础信息（可选：若分析需要基础信息，确保文件存在）
        # （如果你的分析需要课程名称、教师信息等，可从历史任务中提取，无需额外文件）
        basic_info = {
            'courseName': history_task.get('courseName', ''),
            'teacherName': history_task.get('teacherName', ''),
            'school': history_task.get('school', ''),
            # 其他需要的基础信息，从 task_history 中提取
        }

        # 6. 更新历史任务状态为「排队中」
        task_history[video_id].update({
            'status': '排队中',
            'error': None,  # 清空之前的错误信息
            'startedAt': None,  # 重置开始时间
            'completedAt': None,  # 重置完成时间
            'reanalyzeInitiateTime': datetime.now().isoformat(),  # 记录发起重新分析的时间
            'reanalyzed': True,  # 标记为「重新分析」任务，
            'reanalyzedBy': current_username  # 记录发起重新分析的用户
        })
        # 立即持久化状态变更
        save_task_history()

    # 7. 将任务加入分析队列，触发重新分析
    analysis_queue.put(video_id)

    # 8. 返回成功响应
    return jsonify({
        'code': 200,
        'message': '成功',
        'dataMap': {
            'videoId': video_id,
            'status': '排队中',
            'filename': saved_filename,
            'reanalyzeInitiateTime': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            'msg': '已加入重新分析队列，等待处理'
        }
    })



# 任务个数统计
@app.route('/api/task-stats', methods=['GET'])
@require_role(["super_admin", "admin", "user"])  # 仅登录用户可访问
def task_stats(current_username, current_role):
    """
    统计任务状态：
    - 管理员：统计所有用户的任务
    - 普通用户：仅统计自己的任务
    """
    stats = {
        "total": 0,
        "processing": 0,
        "completed": 0,
        "queued": 0,
        "saved": 0,
        "failed": 0  # 新增：失败任务数
    }

    with task_lock:
        # 1. 按角色筛选任务
        if current_role == "user":
            # 普通用户：仅统计自己上传的任务
            filtered_tasks = [
                task for task in task_history.values()
                if task.get('uploader') == current_username
            ]
        else:
            # 管理员：统计所有任务
            filtered_tasks = task_history.values()

        for record in filtered_tasks:
            status = record.get('status')

            if status == 'saved':
                stats['saved'] += 1
            elif status == 'queued':
                stats['queued'] += 1
            elif status == 'processing':
                stats['processing'] += 1
            elif status == 'completed':
                stats['completed'] += 1
            elif status == 'failed':
                stats['failed'] += 1

        # total = 所有任务总数
        stats['total'] = len(task_history)

    return jsonify(
        {
            "code":200,
            "message":"成功",
            "data":stats,
            "current_role": current_role,
            "scope": "all" if current_role in ["super_admin", "admin"] else "self"  # 统计范围
        }
    )



# 暂存任务启动
# curl -X POST "http://localhost:5000/api/start-analysis/20250821153000" -H "Content-Type: application/x-www-form-urlencoded"
@app.route('/api/start-analysis/<video_id>', methods=['POST'])
@require_role(["super_admin", "admin", "user"])  # 仅登录用户可访问
def start_analysis(current_username, current_role,video_id):
    """
    将一个暂存的视频任务启动分析
    """
    # 1. 检查任务是否存在
    if video_id not in task_history:
        return jsonify({
            "code": 404,
            "message": "失败",
            'error': '任务不存在'
        })

    record = task_history[video_id]

    # 2. 权限校验：仅管理员/任务上传者可启动
    task_uploader = record.get('uploader')
    if current_role == "user" and task_uploader != current_username:
        return jsonify({
            "code": 403,
            "message": "失败",
            'error': '权限不足：仅任务上传者或管理员可启动分析'
        })

    # 2. 检查当前状态是否为 "saved"
    if record['status'] != 'saved':
        return jsonify({
            "code": 400,
            "message": "失败",
            'error': f'该任务无法启动分析，当前状态：{record["status"]}'
        })

    # 3. 获取视频文件路径，检查文件是否存在
    video_filename = record['filename']
    video_path = os.path.join(app.config['UPLOAD_FOLDER'], video_filename)
    if not os.path.exists(video_path):
        return jsonify({
            "code": 400,
            "message": "失败",
            'error': '视频文件丢失，无法分析'
        })

    # 4. 更新 task_history 状态为 "queued"
    current_time = datetime.now().isoformat()
    task_history[video_id]['status'] = 'queued'
    task_history[video_id]['createdAt'] = current_time  # 更新创建时间为启动分析时间
    task_history[video_id]['startedAt'] = current_time  # 记录开始分析时间
    task_history[video_id]['startedBy'] = current_username  # 记录启动分析的用户
    save_task_history()  # ✅ 立即持久化

    # 5. 在运行时任务池中创建任务记录（同步新字段）
    with task_lock:
        if video_id not in tasks:
            # 构建符合新参数的 video_info
            video_info = {
                "uploader": current_username,  # 新增：记录上传者用户名（关键！用于后续筛选）
                'courseName': record.get('courseName'),
                'teacherName': record.get('teacherName'),
                'school': record.get('school'),
                'educationStage': record.get('educationStage'),  # 新增：学段
                'grade': record.get('grade'),
                'teachingAge': record.get('teachingAge'),        # 新增：教龄
                'title': record.get('title'),                    # 新增：职称
                'teachingTime': record.get('teachingTime'),
                'region': record.get('region'),                  # 新增：地区
                'courseType': record.get('courseType'),
                'className': record.get('className'),            # 调整：原class改为className
                'teacherAge': record.get('teacherAge'),          # 新增：教师年龄
                'teacherTitle': record.get('teacherTitle'),      # 新增：教师称号
                'courseScore': record.get('courseScore'),        # 调整：课堂得分
                'filename': video_filename
            }

            tasks[video_id] = {
                'video_id': video_id,
                'filename': video_filename,
                'original_filename': video_filename.split('_', 1)[1] if '_' in video_filename else video_filename,
                'upload_time': record.get('uploadTime', current_time),
                'status': '排队中',
                'video_info': video_info,  # 包含新字段的视频信息
                'thumbnail_url': f'/api/thumbnails/{video_id}_thumbnail.jpg',
                'result': None,
                'uploader': task_uploader  # 同步上传者信息
            }

    # 6. 加入分析队列
    analysis_queue.put(video_id)

    # 7. 返回成功
    return jsonify({
        "code": 200,
        "message": "成功",
        "dataMap": {
            'info': "任务已加入分析队列",
            'videoId': video_id,
            'status': 'queued',
            'startedBy': current_username
        }
    })


# 暂存信息编辑
@app.route('/api/update-saved-video/<video_id>', methods=['POST'])
@require_role(["super_admin", "admin", "user"])  # 仅登录用户可访问
def update_saved_video(current_username, current_role,video_id):
    """
    修改状态为 'saved' 的暂存视频元信息
    支持通过 form-data 更新字段，并同步更新 info.json 文件
    """
    # 1. 检查任务是否存在
    if video_id not in task_history:
        return jsonify({
            "code": 404,
            "message": "失败",
            'error': '任务不存在'
        })

    record = task_history[video_id]

    # 2. 权限校验：普通用户仅能修改自己上传的任务
    task_uploader = record.get('uploader')  # 依赖上传接口添加的"uploader"字段
    if current_role == "user" and task_uploader != current_username:
        return jsonify({
            "code": 403,
            "message": "失败",
            'error': '权限不足：仅任务上传者或管理员可修改暂存任务信息'
        })

    # 2. 只允许修改状态为 'saved' 的任务
    if record['status'] != 'saved':
        return jsonify({
            "code": 400,
            "message": "失败",
            'error': f'无法修改：当前任务状态为 "{record["status"]}"，仅允许修改状态为 "saved" 的任务。'
        })

    # 3. 获取表单数据
    form_data = request.form

    # 4. 定义可更新的字段白名单（同步新参数，移除冗余字段）
    updatable_fields = [
        'courseName', 'teacherName', 'school', 'educationStage',  # 新增：educationStage（学段）
        'grade', 'teachingAge', 'title', 'teachingTime',          # 新增：teachingAge（教龄）、title（职称）
        'region', 'courseType', 'className', 'teacherAge',        # 新增：region（地区）、teacherAge（教师年龄）
        'teacherTitle', 'courseScore' ,'teaching_build','ClassRoom'                            # 新增：teacherTitle（教师称号）、courseScore（课堂得分）
        # 移除：teachingBuilding、classroom、operation、uploadTime（非需求字段）
    ]

    updated = False
    update_time = datetime.now().isoformat()

    # 5. 在锁内更新 task_history
    with task_lock:
        for field in updatable_fields:
            new_value = form_data.get(field)
            if new_value is not None:  # 允许空字符串或清空（如故意删除某字段值）
                old_value = record.get(field, '')
                if str(new_value) != str(old_value):
                    record[field] = new_value
                    updated = True

        # 更新时间戳（仅当有实际修改时）
        if updated:
            record['updatedAt'] = update_time
            record['updatedBy'] = current_username  # 新增：记录修改人
            save_task_history()  # ✅ 持久化保存 task_history.json

    # 6. 同步更新 info.json 文件（保持磁盘数据一致）
    if updated:
        info_file_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{video_id}_info.json")
        if os.path.exists(info_file_path):
            try:
                # 读取原 info.json
                with open(info_file_path, 'r', encoding='utf-8') as f:
                    info_data = json.load(f)

                # 更新字段（同步新字段）
                for field in updatable_fields:
                    if form_data.get(field) is not None:
                        info_data[field] = form_data.get(field)
                info_data['updatedAt'] = update_time
                info_data['updatedBy'] = current_username
                # 重写文件（保留缩进和中文）
                with open(info_file_path, 'w', encoding='utf-8') as f:
                    json.dump(info_data, f, ensure_ascii=False, indent=2)
            except Exception as e:
                # 即使 info.json 更新失败，也不中断主流程，仅打印错误
                print(f"⚠️ 无法更新 info.json 文件: {e}")

    # 7. 返回响应
    return jsonify({
        "code": 200,
        "message": "成功",
        "dataMap": {
            'info': '视频信息更新成功' if updated else '未检测到修改',
            'videoId': video_id,
            'updated': updated,
            'updatedAt': update_time if updated else None,
            'updatedBy': current_username if updated else None  # 返回修改人
        }
    })




# 获取视频列表接口
# curl -X GET "http://localhost:5000/api/videos"
@app.route('/api/videos', methods=['GET'])
def get_videos():
    """
    获取所有已上传视频的列表，包含封面、视频地址和元信息
    返回格式：
    [
      {
        "videoId": "20250729101523",
        "filename": "20250729101523_demo.mp4",
        "videoUrl": "/api/use/video/20250729101523_demo.mp4",
        "thumbnailUrl": "/thumbnails/20250729101523_thumbnail.jpg",
        "info": {
          "courseName": "高等数学",
          "teacherName": "张老师",
          "teachingTime": "2025-07-29 上午",
          "uploadTime": "2025-07-29 10:15:23",
          "courseScore": "5",
          "courseType": "必修",
          "school": "XX大学",
          "grade": "大一",
          "teachingBuilding": "主教楼",
          "class": "计算机1班",
          "classroom": "101",
          "operation": "正常授课"
        }
      }
    ]
    """
    videos = []
    upload_folder = app.config['UPLOAD_FOLDER']
    thumbnail_folder = app.config['THUMBNAIL_FOLDER']

    # 如果上传目录不存在，返回空列表
    if not os.path.exists(upload_folder):
        return jsonify([])

    # 遍历上传目录
    for filename in os.listdir(upload_folder):
        file_path = os.path.join(upload_folder, filename)

        # 只处理文件（忽略目录）和允许的视频格式
        if os.path.isfile(file_path) and allowed_file(filename):
            # 提取 videoId（文件名前缀，时间戳）
            if '_' in filename:
                video_id = filename.split('_', 1)[0]
            else:
                video_id = None

            if not video_id or not video_id.isdigit():
                continue  # 跳过不符合命名规则的文件

            # 查找对应的元数据文件
            info_file = f"{video_id}_info.json"
            info_path = os.path.join(upload_folder, info_file)
            if os.path.exists(info_path):
                try:
                    with open(info_path, 'r', encoding='utf-8') as f:
                        info = json.load(f)
                except Exception as e:
                    print(f"读取元数据失败 {info_path}: {e}")
                    info = {}
            else:
                # 如果没有 info.json，使用默认信息
                info = {
                    "courseName": "未知课程",
                    "teacherName": "未知教师",
                    "teachingTime": "",
                    "uploadTime": datetime.fromtimestamp(os.path.getctime(file_path)).strftime('%Y-%m-%d %H:%M:%S'),
                    "courseScore": "",
                    "courseType": "",
                    "school": "",
                    "grade": "",
                    "teachingBuilding": "",
                    "class": "",
                    "classroom": "",
                    "operation": "",
                    'teaching_build':"",
                    "ClassRoom":""
                }

            # 生成封面图路径
            thumbnail_filename = f"{video_id}_thumbnail.jpg"
            thumbnail_path = os.path.join(thumbnail_folder, thumbnail_filename)
            if os.path.exists(thumbnail_path):
                thumbnail_url = f'/api/thumbnails/{thumbnail_filename}'
            else:
                thumbnail_url = '[]'  # 可选：提供默认图

            # 构造视频对象
            video_data = {
                "code": 200,
                "message": "成功",
                "videoId": video_id,
                "filename": filename,
                "videoUrl": f'/api/use/video/{filename}',
                "thumbnailUrl": thumbnail_url,
                "info": info
            }
            videos.append(video_data)

    # 按上传时间倒序排列（videoId 是时间戳）
    videos.sort(key=lambda x: x['videoId'], reverse=True)

    return jsonify({
        'code':200,
        'message':"成功",
        'data':videos
    })



import json
from typing import Dict, List, Any
from flask import request, jsonify as flask_jsonify

# 假设DATA_DIR与报告编辑接口一致（存放video_id_result.json的目录）
DATA_DIR = "./整合结果"
os.makedirs(DATA_DIR, exist_ok=True)

def parse_filter_params(request_args) -> Dict[str, Any]:
    """解析筛选参数，转换范围参数为数字（统一格式，优化版）"""
    # 定义所有支持的参数，避免无效参数传入
    supported_base_params = [
        'courseName', 'teacherName', 'teachingTime', 'school', 'grade',
        'courseType', 'status', 'startUploadTime', 'endUploadTime',
        'teaching_build', 'ClassRoom', 'educationStage','startTeachingDate', 'endTeachingDate'
    ]
    supported_range_params = [
        'minTeachingAge', 'maxTeachingAge', 'minTeacherAge',
        'maxTeacherAge', 'minCourseScore', 'maxCourseScore'
    ]

    # 过滤无效参数（只保留支持的参数）
    query_params = {}
    for param in supported_base_params + supported_range_params:
        query_params[param] = request_args.get(param, '').strip()

    # 转换范围参数为数字（空值设为None）
    try:
        return {
            'base': {k: v for k, v in query_params.items() if k in supported_base_params},
            'range': {
                'min_teaching_age': int(query_params['minTeachingAge']) if query_params['minTeachingAge'] else None,
                'max_teaching_age': int(query_params['maxTeachingAge']) if query_params['maxTeachingAge'] else None,
                'min_teacher_age': int(query_params['minTeacherAge']) if query_params['minTeacherAge'] else None,
                'max_teacher_age': int(query_params['maxTeacherAge']) if query_params['maxTeacherAge'] else None,
                'min_course_score': float(query_params['minCourseScore']) if query_params['minCourseScore'] else None,
                'max_course_score': float(query_params['maxCourseScore']) if query_params['maxCourseScore'] else None,
            }
        }
    except ValueError as e:
        # 优化错误提示，明确哪个参数无效
        raise ValueError(f"范围参数格式错误：{str(e)}（教龄/年龄需为整数，得分需为小数）")
from datetime import datetime

def filter_videos(videos: List[Dict[str, Any]], parsed_params: Dict[str, Any]) -> List[Dict[str, Any]]:
    base_params = parsed_params['base']
    range_params = parsed_params['range']
    filtered = []

    # 日期格式：仅处理年月日（忽略时间）
    DATE_FORMAT = "%Y-%m-%d"

    # 授课日期范围检查（核心逻辑）
    def teaching_date_range_check(video_teaching_time):
        """
        仅比较日期部分：提取视频时间的年月日，与筛选日期范围匹配
        :param video_teaching_time: 视频的teachingTime字段（如"2025-08-20 10:00"）
        :return: True=日期在范围内，False=不在
        """
        start_date_str = base_params['startTeachingDate']
        end_date_str = base_params['endTeachingDate']

        # 无筛选日期时直接匹配
        if not start_date_str and not end_date_str:
            return True

        # 1. 提取视频时间的日期部分（容错处理）
        try:
            # 先按完整格式解析，再提取日期
            full_time = datetime.strptime(video_teaching_time.strip(), "%Y-%m-%d %H:%M")
            video_date = full_time.date()  # 仅保留年月日
        except (ValueError, AttributeError):
            # 格式错误（如"2025/08/20"）或空值，视为不匹配
            return False

        # 2. 解析筛选的开始/结束日期（仅年月日）
        start_date = None
        if start_date_str:
            try:
                start_date = datetime.strptime(start_date_str.strip(), DATE_FORMAT).date()
            except ValueError:
                # 开始日期格式错误，忽略该条件
                pass

        end_date = None
        if end_date_str:
            try:
                end_date = datetime.strptime(end_date_str.strip(), DATE_FORMAT).date()
            except ValueError:
                # 结束日期格式错误，忽略该条件
                pass

        # 3. 日期范围判断（仅比较年月日）
        if start_date and end_date:
            return start_date <= video_date <= end_date
        elif start_date:
            return video_date >= start_date
        elif end_date:
            return video_date <= end_date

        return True  # 参数格式错误时视为匹配

    # 其他匹配函数（fuzzy_match/exact_match等保持不变）
    def fuzzy_match(param_key, video_key):
        nonlocal match
        param = base_params[param_key]
        if not param:
            return
        video_val = str(video.get(video_key, "")).strip()
        if not video_val or param not in video_val:
            match = False

    def exact_match(param_key, video_key):
        nonlocal match
        param = base_params[param_key]
        if not param:
            return
        video_val = str(video.get(video_key, "")).strip()
        if video_val != param:
            match = False

    def range_check_int(range_key_min, range_key_max, video_key):
        nonlocal match
        min_val = range_params[range_key_min]
        max_val = range_params[range_key_max]
        if min_val is None and max_val is None:
            return
        video_val_str = str(video.get(video_key, "")).strip()
        if not video_val_str:
            match = False
            return
        try:
            video_val = int(video_val_str)
        except ValueError:
            match = False
            return
        if min_val is not None and video_val < min_val:
            match = False
        if max_val is not None and video_val > max_val:
            match = False

    def range_check_float(range_key_min, range_key_max, video_key):
        nonlocal match
        min_val = range_params[range_key_min]
        max_val = range_params[range_key_max]
        if min_val is None and max_val is None:
            return
        video_val_str = str(video.get(video_key, "")).strip()
        if not video_val_str:
            match = False
            return
        try:
            video_val = float(video_val_str)
        except ValueError:
            match = False
            return
        if min_val is not None and video_val < min_val:
            match = False
        if max_val is not None and video_val > max_val:
            match = False

    # 遍历筛选视频
    for video in videos:
        match = True
        video_id = video.get('videoId', '未知ID')

        # 授课日期范围筛选（核心）
        video_teaching_time = str(video.get('teachingTime', "")).strip()
        if not teaching_date_range_check(video_teaching_time):
            match = False

        # 其他筛选条件（保持不变）
        if match:
            fuzzy_match('courseName', 'courseName')
            fuzzy_match('teacherName', 'teacherName')
            fuzzy_match('school', 'school')
            exact_match('grade', 'grade')
            exact_match('courseType', 'courseType')
            exact_match('status', 'status')
            exact_match('teaching_build', 'teaching_build')
            exact_match('ClassRoom', 'ClassRoom')
            exact_match('educationStage', 'educationStage')

            # 上传时间筛选
            upload_time = str(video.get('uploadTime', "")).strip()
            start_time = base_params['startUploadTime']
            end_time = base_params['endUploadTime']
            if start_time and upload_time < start_time:
                match = False
            if end_time and upload_time > end_time:
                match = False

            # 范围筛选
            if match:
                range_check_int('min_teaching_age', 'max_teaching_age', 'teachingAge')
                range_check_int('min_teacher_age', 'max_teacher_age', 'teacherAge')
                range_check_float('min_course_score', 'max_course_score', 'courseScore')

        if match:
            filtered.append(video)
    return filtered
def get_file_path(video_id: str) -> str:
    """根据video_id生成对应的JSON报告文件路径"""
    return os.path.join(DATA_DIR, f"{video_id}_result.json")
def calculate_average(data_list: List[float]) -> float:
    """工具函数：计算列表平均值（处理空列表情况）"""
    if not data_list or all(v == 0 for v in data_list):
        return 0.0
    valid_data = [v for v in data_list if v > 0]
    return round(sum(valid_data) / len(valid_data), 2) if valid_data else 0.0
def jsonify1(data: Dict[str, Any]):
    """自定义jsonify函数，解决中文Unicode转义问题"""
    response = flask_jsonify(data)
    response.data = json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8')
    response.headers['Content-Type'] = 'application/json; charset=utf-8'
    return response


# 支持多条件筛选接口 页码
# curl "http://localhost:5000/api/videos/filter?page=1&per_page=20&minTeachingAge=3&maxTeachingAge=100&minTeacherAge=0&maxTeacherAge=100&minCourseScore=10"
import math

@app.route('/api/videos/filter', methods=['GET'])
@require_role(["super_admin", "admin", "user"])  # 需登录才能筛选
def filter_videos_api(current_username, current_role):   # 接收当前用户和角色
    """带分页功能的视频筛选接口（复用公共筛选逻辑）"""
    # 1. 分页参数处理
    try:
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 20))
        per_page = min(max(1, per_page), 100)  # 限制每页1-100条
    except ValueError:
        return jsonify1({
            "code": 400,
            "message": "失败",
            "error": "page/per_page 必须是有效整数"
        })

    # 2. 获取原始数据（与分析接口共用数据源）
    try:
        task_history_res = get_task_history()  # 调用内部task-history接口
        task_history_json = task_history_res.get_json()
        all_videos = task_history_json.get('data', [])
    except Exception as e:
        return jsonify1({
            "code": 500,
            "message": "失败",
            "error": f"获取任务历史数据失败：{str(e)}"
        })

    if current_role == "user":
        # 普通用户仅能查看自己上传的视频（匹配uploader字段）
        filtered_by_role = [video for video in all_videos if video.get("uploader") == current_username]
    else:
        # 超级管理员/普通管理员可查看所有视频
        filtered_by_role = all_videos

    # 3. 解析筛选参数
    try:
        parsed_params = parse_filter_params(request.args)
    except ValueError as e:
        return jsonify1({
            "code": 400,
            "message": "失败",
            "error": str(e)
        })

    # 优化：打印筛选参数日志
    print(f"📌 筛选参数：{parsed_params}")
    print(f"📌 权限过滤后视频数量：{len(filtered_by_role)}")
    # 4. 筛选视频（复用公共函数）
    filtered_videos = filter_videos(filtered_by_role, parsed_params)
    # 优化：打印筛选结果日志
    print(f"📌 筛选后视频数量：{len(filtered_videos)}")

    # 5. 排序（保持原有逻辑）
    sort_by = request.args.get('sort_by', 'videoId').strip()
    order = request.args.get('order', 'desc').strip().lower()
    valid_sort_fields = {
        'videoId': lambda x: x.get('videoId', ''),
        'courseScore': lambda x: float(x.get('courseScore', 0) or 0),
        'teachingTime': lambda x: x.get('teachingTime', ''),
        'uploadTime': lambda x: x.get('uploadTime', ''),
    }
    if sort_by not in valid_sort_fields:
        return jsonify1({
            "code": 400,
            "message": "失败",
            "error": f"不支持的排序字段：{sort_by}，可选值：{list(valid_sort_fields.keys())}"
        })
    if order not in ['asc', 'desc']:
        return jsonify1({
            "code": 400,
            "message": "失败",
            "error": "order 参数必须为 'asc' 或 'desc'"
        })
    filtered_videos.sort(key=valid_sort_fields[sort_by], reverse=(order == 'desc'))

    # 6. 分页处理
    total_items = len(filtered_videos)
    total_pages = math.ceil(total_items / per_page) if total_items > 0 else 1
    start_idx = (page - 1) * per_page if page <= total_pages else 0
    paginated_videos = filtered_videos[start_idx:start_idx + per_page]

    # 7. 响应结果
    return jsonify1({
        "code": 200,
        "message": "成功",
        "data": {"items": paginated_videos},
        "dataMap": {
            "total_items": total_items,
            "total_pages": total_pages,
            "current_page": page,
            "per_page": per_page,
            "note": "普通用户仅显示自己上传的视频" if current_role == "user" else "管理员显示所有用户的视频"  # 补充权限说明
        }
    })




# 细分项得分
@app.route('/api/analyze_teaching_data', methods=['GET'])
@require_role(["super_admin", "admin", "user"])  # 仅登录用户可访问
def analyze_teaching_data(current_username, current_role):
    """
    教学数据分析接口（基于筛选条件）
    请求参数：与/api/videos/filter相同的筛选参数（无需分页参数）
    返回：筛选后视频的分析结果（绘图数据、平均值等）
    """
    # 1. 解析筛选参数
    try:
        parsed_params = parse_filter_params(request.args)
    except ValueError as e:
        return jsonify({"code": 400, "message": "失败", "error": str(e)}), 400

    # 2. 获取原始视频数据（与筛选接口同源）
    try:
        task_history_res = get_task_history()
        task_history_json = task_history_res.get_json()
        all_videos = task_history_json.get('data', [])
    except Exception as e:
        return jsonify({"error": f"获取任务历史数据失败：{str(e)}"}), 500

    # ---------------------- 仅新增：按角色筛选数据 ----------------------
    if current_role == "user":
        # 普通用户仅保留自己上传的视频（匹配uploader字段）
        filtered_by_role = [video for video in all_videos if video.get("uploader") == current_username]
    else:
        # 管理员/超级管理员保留所有视频（不改变原有逻辑）
        filtered_by_role = all_videos

    # 3. 筛选得到符合条件的视频
    filtered_videos = filter_videos(filtered_by_role, parsed_params)
    target_video_ids = [video.get('videoId') for video in filtered_videos if video.get('videoId')]
    target_video_ids = list(set(target_video_ids))  # 去重
    total_filtered = len(target_video_ids)

    # 4. 若无符合条件的视频，直接返回空结果
    if total_filtered == 0:
        return jsonify({
            'plot_data': {
                'time': [], '课堂总得分': [], '师生行为得分': [], '师生话语得分': [], '师生情绪得分': []
            },
            'course_count': 0,
            '课堂平均得分': 0.0,
            '平均课堂语速': 0.0,
            '平均课堂专注度': 0.0,
            'debug_info': "未找到符合筛选条件的视频"
        })

    # 5. 遍历筛选后的video_id，读取对应文件并分析
    course_data: List[Dict[str, Any]] = []
    processed_count = 0  # 成功处理的文件数

    for video_id in target_video_ids:
        file_path = get_file_path(video_id)
        if not os.path.exists(file_path):
            app.logger.warning(f"视频{video_id}的报告文件不存在：{file_path}")
            continue

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # 提取教学评分数据
            teaching_rating = data.get('teaching_rating', {})
            current_behavior = round(float(teaching_rating.get('师生行为得分', 0.0)), 2)
            current_discourse = round(float(teaching_rating.get('教学话语得分', 0.0)), 2)
            current_emotion = round(float(teaching_rating.get('师生情绪得分', 0.0)), 2)
            current_total = calculate_average([current_behavior, current_discourse, current_emotion])

            # 提取语速数据
            current_speak_speed = 0.0
            speaking_analyze = data.get('speaking_analyze', {}).get('result', {})
            other_analysis_str = speaking_analyze.get('其他话语分析结果', '').strip()
            if other_analysis_str:
                try:
                    other_analysis = json.loads(other_analysis_str)
                    speak_speed_list = other_analysis.get('other_discourse_analysis', {}).get('speak_speed', [])
                    if isinstance(speak_speed_list, list) and speak_speed_list:
                        current_speak_speed = calculate_average([float(v) for v in speak_speed_list])
                except (json.JSONDecodeError, KeyError) as e:
                    app.logger.warning(f"视频{video_id}语速解析失败：{str(e)}")

            # 提取专注度数据
            current_focus = 0.0
            try:
                cv_content = data.get('CV_Recognise_content', {})
                cv_result = cv_content.get('result', {})
                if cv_result.get('code') == 0 and cv_result.get('msg') == 'ok':
                    cv_data = cv_result.get('data', {})
                    stu_raise_head = cv_data.get('stu_raiseHead_num', {})
                    stu_max_num = cv_data.get('stu_max_num', 1)
                    if stu_raise_head and stu_max_num > 0:
                        raise_head_values = [float(v) for k, v in stu_raise_head.items() if isinstance(v, (int, float))]
                        if raise_head_values:
                            avg_raise_head = calculate_average(raise_head_values)
                            current_focus = round((avg_raise_head / stu_max_num) * 100, 2)
            except Exception as e:
                app.logger.warning(f"视频{video_id}专注度解析失败：{str(e)}")

            # 记录当前视频的分析数据
            course_data.append({
                'video_id': video_id,
                'total_score': current_total,
                'behavior_score': current_behavior,
                'discourse_score': current_discourse,
                'emotion_score': current_emotion,
                'speak_speed_avg': current_speak_speed,
                'focus_avg': current_focus
            })
            processed_count += 1

        except Exception as e:
            app.logger.error(f"处理视频{video_id}的文件时出错：{str(e)}")
            continue

    # 6. 整理分析结果
    course_data.sort(key=lambda x: x['video_id'])  # 按video_id排序
    plot_data = {
        'time': [item['video_id'] for item in course_data],
        '课堂总得分': [item['total_score'] for item in course_data],
        '师生行为得分': [item['behavior_score'] for item in course_data],
        '师生话语得分': [item['discourse_score'] for item in course_data],
        '师生情绪得分': [item['emotion_score'] for item in course_data]
    }

    # 7. 计算平均值
    all_total_scores = [item['total_score'] for item in course_data]
    all_speak_speeds = [item['speak_speed_avg'] for item in course_data]
    all_focus_avgs = [item['focus_avg'] for item in course_data]

    # 8. 返回最终结果
    return jsonify({
        'code':200,
        'message':'成功',
        'data':
            {
            'plot_data': plot_data,
            'course_count': processed_count,
            '课堂平均得分': calculate_average(all_total_scores),
            '平均课堂语速': calculate_average(all_speak_speeds),
            '平均课堂专注度': calculate_average(all_focus_avgs),
            'debug_info': f"符合筛选条件的视频共{total_filtered}个，成功处理{processed_count}个（部分可能无报告文件）"
            }
    })




# 分析结果读取
# curl -X POST http://127.0.0.1:5000/api/get_json_data -H "Content-Type: application/json" -d "{\"video_id\": \"20250815213329\"}"
JSON_FILES_DIR = r".\整合结果"
@app.route('/api/get_json_data', methods=['POST'])
@require_role(["super_admin", "admin", "user"])  # 仅新增：拦截未登录用户
def get_json_data(current_username, current_role):
    try:
        # 从请求中获取video_id参数
        data = request.get_json()
        video_id = data.get('video_id')

        if not video_id:
            return jsonify({
                "code":400,
                "message":"失败",
                "error": "缺少必要参数: video_id"
            })

        # ---------------------- 仅新增：权限校验 ----------------------
        # 加载任务历史，确认视频的上传者
        def load_task_history():
            TASK_HISTORY_FILE = "./整合结果/data/task_history.json"  # 替换为你的实际路径
            try:
                with open(TASK_HISTORY_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception:
                return {}

        task_history_dict = load_task_history()
        task_info = task_history_dict.get(video_id)

        # 普通用户仅能读取自己上传的视频结果
        if current_role == "user" and task_info:
            task_uploader = task_info.get("uploader")
            if task_uploader != current_username:
                return jsonify({
                    "code": 403,
                    "message": "失败",
                    "error": "权限不足：仅任务上传者或管理员可查看分析结果"
                })

        # 拼接完整的文件名和路径
        filename = f"{video_id}_result.json"
        file_path = os.path.join(JSON_FILES_DIR, filename)
        print("###########",file_path)

        # 检查文件是否存在
        if not os.path.exists(file_path):
            return jsonify({
                "code": 404,
                "message": "失败",
                "error": f"文件不存在: {filename}"
            })

        # 读取JSON文件内容
        with open(file_path, 'r', encoding='utf-8') as f:
            json_data = json.load(f)

        # 将JSON数据返回给前端
        return jsonify(
            {
                'code':200,
                'message':"成功",
                'data':json_data
            })

    except json.JSONDecodeError:
        return jsonify({
            "code": 404,
            "message": "失败",
            "error": "文件内容不是有效的JSON格式"}), 500
    except Exception as e:
        return jsonify({
            "code": 404,
            "message": "失败",
            "error": f"处理请求时发生错误: {str(e)}"}), 500



# 删除
import psutil
from flask import jsonify, request
import json
# curl -X DELETE "http://localhost:5000/api/delete-video" -H "Content-Type: application/json" -d "{\"videoId\": \"20250815212652\"}"
@app.route('/api/delete-video', methods=['DELETE'])
@require_role(["super_admin", "admin", "user"])  # 仅新增：拦截未登录用户
def delete_video(current_username, current_role):
    """
    :return:
    {
      "deleted": [
        "video"
      ],
      "msg": "视频及相关资源已成功删除",
      "success": true,
      "videoId": "20250815212652"
    }
    """
    print("=== 收到删除请求 ===")
    print("Raw body:", request.get_data())
    print("Headers:", dict(request.headers))

    # 强制解析 JSON
    data = request.get_json(force=True)
    if not data:
        return jsonify({
            "code": 400,
            "message": "失败",
            'error': '请求体为空或不是有效 JSON'
        })

    video_id = data.get('videoId')
    if not video_id:
        return jsonify({
            "code": 400,
            "message": "失败",
            'error': '缺少 videoId'
        })

    # ---------------------- 仅新增：权限校验 ----------------------
    # 加载任务历史，确认视频的上传者
    def load_task_history():
        TASK_HISTORY_FILE = "./整合结果/data/task_history.json"  # 替换为你的实际路径
        try:
            with open(TASK_HISTORY_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}

    task_history_dict = load_task_history()
    task_info = task_history_dict.get(video_id) or task_history.get(video_id)  # 同时检查内存和持久化数据

    # 普通用户仅能删除自己上传的视频
    if current_role == "user" and task_info:
        task_uploader = task_info.get("uploader")
        if task_uploader != current_username:
            return jsonify({
                "code": 403,
                "message": "失败",
                "error": "权限不足：仅任务上传者或管理员可删除视频"
            })

    print(f"正在删除 videoId: {video_id}")

    # 从任务中移除
    with task_lock:
        tasks.pop(video_id, None)
        history_record = task_history.pop(video_id, None)

    # 尝试确定文件名
    filename = None
    if history_record:
        filename = history_record.get('filename')  # 如：20250815212652_test.mp4
    else:
        # 备用：查找以 videoId 开头的视频文件
        upload_folder = app.config['UPLOAD_FOLDER']
        for f in os.listdir(upload_folder):
            if f.startswith(video_id) and f.endswith(('.mp4', '.mov', '.webm', '.avi')):
                filename = f
                break

    if not filename:
        return jsonify({
            "code": 404,
            "message": "失败",
            'error': '未找到该视频的文件'
        })

    # 构建路径
    video_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    info_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{video_id}_info.json")
    thumbnail_path = os.path.join(app.config['THUMBNAIL_FOLDER'], f"{video_id}_thumbnail.jpg")

    deleted_items = []
    errors = []

    # 检查文件是否被占用
    def is_file_locked(path):
        if not os.path.exists(path):
            return False
        try:
            os.rename(path, path)  # 尝试重命名自己，测试是否可写
            return False
        except OSError:
            return True

    # 删除视频文件
    try:
        if os.path.exists(video_path):
            if is_file_locked(video_path):
                errors.append("视频文件正在被使用（可能被播放器、系统预览占用）")
            else:
                os.remove(video_path)
                deleted_items.append('video')
    except Exception as e:
        errors.append(f"删除视频失败: {str(e)}")

    # 删除 info.json
    try:
        if os.path.exists(info_path):
            os.remove(info_path)
            deleted_items.append('info')
    except Exception as e:
        errors.append(f"删除 info.json 失败: {str(e)}")

    # 删除缩略图
    try:
        if os.path.exists(thumbnail_path):
            os.remove(thumbnail_path)
            deleted_items.append('thumbnail')
    except Exception as e:
        errors.append(f"删除缩略图失败: {str(e)}")

    # 持久化 task_history
    if history_record:
        save_task_history()

    # 返回结果
    if errors:
        return jsonify({
            "code": 500,
            "message": "失败",
            "dataMap":{
                'videoId': video_id,
                'deleted': deleted_items,
                'errors': errors
                }
        })

    return jsonify({
        "code": 200,
        "message": "成功",
        "dataMap":{
            'videoId': video_id,
            'msg': '视频及相关资源已成功删除',
            'deleted': deleted_items
        }
    })



# 视频播放接口
# http://localhost:5000/api/use/video/20250806101430_课堂视频.mp4
# curl -X GET "http://localhost:5000/api/use/video/20250806101430_课堂视频.mp4" -o "play_video.mp4"
@app.route('/api/use/video/<filename>', methods=['GET'])
def play_video(filename):
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    if not os.path.exists(file_path):
        return jsonify({'error': 'File not found'}), 404
    return send_file(file_path, as_attachment=False)  # as_attachment=False 可在浏览器播放


# 封面图访问
# http://localhost:5000/api/thumbnails/20250806101430_thumbnail.jpg
# curl -X GET "http://localhost:5000/api/thumbnails/20250806101430_thumbnail.jpg" -o "20250806101430_thumbnail.jpg"
@app.route('/api/thumbnails/<filename>')
def serve_thumbnail(filename):
    return send_from_directory(app.config['THUMBNAIL_FOLDER'], filename)



VIDEO_DIRECTORY = "./uploads"
# 确保视频目录存在
if not os.path.exists(VIDEO_DIRECTORY):
    os.makedirs(VIDEO_DIRECTORY)


# 视频下载
# http://127.0.0.1:5000/api/download-video?videoId=20250807101658
@app.route('/api/download-video', methods=['GET'])
def download_video():
    """
    通过视频ID下载视频文件
    请求参数: videoId - 视频唯一标识
    """
    # 获取前端传递的视频ID参数
    video_id = request.args.get('videoId')

    if not video_id:
        return jsonify({
            "code": 400,
            "message": "失败",
            "error": "缺少视频ID参数：videoId"
        })

    # 查找匹配的视频文件（videoId是文件名的前缀）
    video_filename = None
    # 遍历视频目录下的所有文件
    for filename in os.listdir(VIDEO_DIRECTORY):
        # 检查文件名是否以videoId开头，且是视频文件
        if filename.startswith(video_id) and filename.lower().endswith(('.mp4', '.mov', '.webm', '.avi')):
            video_filename = filename
            break

    # 检查是否找到对应视频文件
    if not video_filename:
        return jsonify({
            "code": 404,
            "message": "失败",
            "error": f"未找到ID为 '{video_id}' 的视频文件"
        })

    # 构建完整视频路径
    video_path = os.path.join(VIDEO_DIRECTORY, video_filename)

    # 确定视频MIME类型
    def get_video_mimetype(filename):
        if filename.lower().endswith('.mp4'):
            return 'video/mp4'
        elif filename.lower().endswith('.mov'):
            return 'video/quicktime'
        elif filename.lower().endswith('.webm'):
            return 'video/webm'
        elif filename.lower().endswith('.avi'):
            return 'video/x-msvideo'
        return 'application/octet-stream'

    mimetype = get_video_mimetype(video_filename)

    # 发送文件供下载
    return send_from_directory(
        VIDEO_DIRECTORY,
        video_filename,
        as_attachment=True,  # 强制浏览器下载而不是播放
        mimetype=mimetype,
        download_name=video_filename  # 指定下载时的文件名
    )








"""
教学内容总结 || 教学评分 || 综合评价  魏逸凡
师生行为：  教师行为（讲解、指导、巡视） || 学生行为 || 其他教学行为（轨迹、注意力、抬头率） || 数据解读  刘宇轩
师生话语分析：
 话语形式（陈述、提问..） 李允晨
 话语功能（知识理解、个人表达。。） || 数据解读  程金鑫
 其他话语分析  语速、关键词、口头语、违规词  || 数据解读  唐正
师生情绪：   刘宇轩  
问题分析与教学建议：  魏逸凡
"""



# 视频 转 CSV文本
# curl "http://localhost:5000/api/video_to_txt?video_id=20250807103203"
# http://localhost:5000/api/video_to_txt?video_id=20250807103203
from modules.main import audio_to_data
import shutil
@app.route('/api/video_to_txt')
def video_to_txt():
    """
    :return:
    {
      "cv_speak_path": "./csv_CV_result/20250820110529_result_cv.json",
      "output_file": "./csv_results/20250820110529_result.csv"
    }
    """
    video_id = request.args.get('video_id')
    if not video_id:
        return jsonify({
            "code": 400,
            "message": "失败",
            "error": "缺少视频ID参数：video_id"
        })

    # 2. 检查该videoId对应的CSV是否已存在（缓存检查）
    csv_filename = f"{video_id}_result.csv"  # 用videoId命名CSV，确保唯一
    csv_path = os.path.join(app.config['CSV_FOLDER'], csv_filename)

    nlp_filename = f"{video_id}_nlp.json"
    nlp_json = os.path.join(app.config['nlp_json'], nlp_filename)


    cv_speak = f"{video_id}_result_cv.json"  # 用videoId命名json，确保唯一
    cv_speak_path = os.path.join(app.config['CSV_SPEAK'], cv_speak)

    # 确保对话文本和CV数据都存在
    if os.path.exists(csv_path):
        if os.path.exists(cv_speak_path):
            if os.path.exists(nlp_json):
                info_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{video_id}_info.json")
                video_path = ""
                if os.path.exists(info_path):
                    with open(info_path, 'r', encoding='utf-8') as f:
                        video_info = json.load(f)
                    video_filename = video_info.get('filename')
                    if video_filename:
                        video_path = os.path.abspath(os.path.join(app.config['UPLOAD_FOLDER'], video_filename))
            # 已存在，直接返回缓存的CSV路径
                return jsonify({
                    "code": 400,
                    "message": "失败",
                    "output_file": os.path.abspath(csv_path),
                    "cv_speak_path":os.path.abspath(cv_speak_path),
                    "nlp_json":os.path.abspath(nlp_json),
                    "video_path":video_path
                }
                )


    # 3. 缓存不存在，需要生成：通过videoId找到原始视频路径
    # 3.1 读取视频信息文件（upload接口保存的info.json）
    info_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{video_id}_info.json")
    if not os.path.exists(info_path):
        return jsonify({
            "code": 404,
            "message": "失败",
            "error": f"视频不存在（videoId：{video_id}）"}
        )


    # 3.2 从info.json中获取视频文件名，构造视频路径
    with open(info_path, 'r', encoding='utf-8') as f:
        video_info = json.load(f)
    video_filename = video_info.get('filename')
    if not video_filename:
        return jsonify({
            "code": 500,
            "message": "失败",
            "error": f"视频信息损坏（videoId：{video_id}）"
        })

    video_path = os.path.join(app.config['UPLOAD_FOLDER'], video_filename)
    if not os.path.exists(video_path):
        return jsonify({
            "code": 404,
            "message": "失败",
            "error": f"视频文件已删除（videoId：{video_id}）"
        })


    # 4. 调用工具生成CSV（仅第一次执行）
    # 阿里云api
    LLM_API_KEY = api_key1


    audio_processor = audio_to_data(APPID, SECRET_KEY, video_path, LLM_API_KEY)
    temp_csv_path = audio_processor.process_audio_file()  # 临时CSV路径

    print("##############",temp_csv_path)
    # 5. 将生成的CSV保存到缓存目录（用videoId命名，便于后续查找）
    shutil.copy(temp_csv_path[3], nlp_json)  # nlp 的json文件
    shutil.copy(temp_csv_path[1], csv_path)  # 复制到目标路径
    shutil.copy(temp_csv_path[2], cv_speak_path)  # 复制到目标路径
    print(f"视频转CSV完成（videoId：{video_id}），speak保存路径：{csv_path}")
    print(f"视频转json完成（videoId：{video_id}），cv_speak保存路径：{cv_speak_path}")
    print(f"视频转json完成（videoId：{video_id}），nlp_json保存路径：{nlp_json}")
    return jsonify({
        "code": 200,
        "message": "成功",
        "output_file": os.path.abspath(csv_path),
        "cv_speak_path":os.path.abspath(cv_speak_path),
        "nlp_json":os.path.abspath(nlp_json),
        "video_path":os.path.abspath(video_path)
    })



# 将CSV文件内容传递到前端
# 师生话语 对话内容 video_id
import csv
@app.route('/api/csv-data')
def get_csv_data():
    """专门用于提供CSV数据的接口"""
    # 1. 获取前端传递的videoId
    video_id = request.args.get('video_id')
    if not video_id:
        return jsonify({
            "code": 400,
            "message": "失败",
            "error": "缺少视频ID参数：video_id"})

    # 2. 构建CSV文件路径（与video_to_txt接口保持一致的命名规则）
    csv_filename = f"{video_id}_result.csv"
    csv_path = os.path.join(app.config['CSV_FOLDER'], csv_filename)

    # 3. 检查CSV文件是否已存在
    if os.path.exists(csv_path):
        print(f"CSV文件已存在（videoId：{video_id}），直接使用缓存：{csv_path}")
        # 直接使用已存在的CSV文件
        input_file = csv_path
    else:
        print(f"CSV文件不存在（videoId：{video_id}），调用接口生成")
        # 调用视频转CSV接口生成文件
        videos_response = requests.get(
            "http://127.0.0.1:5000/api/video_to_txt",
            params={"video_id": video_id}
        )
        # 处理接口调用错误
        try:
            videos_response.raise_for_status()
        except requests.exceptions.HTTPError as e:
            return jsonify({
            "code": 500,
            "message": "失败",
                "error": f"调用视频转文本接口失败：{str(e)}"})

        txt_csv_path = videos_response.json()
        # 检查返回结果是否包含有效路径
        if not txt_csv_path or 'output_file' not in txt_csv_path:
            return jsonify({
                "code": 500,
                "message": "失败",
                "error": "视频转文本接口返回格式错误"})

        input_file = txt_csv_path['output_file']


    # 检查CSV文件是否存在
    if not os.path.exists(input_file):
        return jsonify({
            "code": 404,
            'status': 'error',
            'message': f'未找到CSV文件 {input_file}'
        })

    # 读取CSV文件内容
    data = []
    try:
        with open(input_file, mode='r', encoding='utf-8') as file:
            csv_reader = csv.reader(file)
            # 获取表头
            headers = next(csv_reader)
            # 获取数据行
            rows = [row for row in csv_reader]

            data = {
                'headers': headers,
                'rows': rows
            }

        return jsonify({
            "code": 200,
            "message": "成功",
            'data': data
        })
    except Exception as e:
        return jsonify({
            "code": 500,
            "message": "失败",
            'error': f'读取CSV文件失败: {str(e)}'
        })



import pandas as pd
EXCEL_FILE = "编码结果表格.xlsx"
# 将excel文件内容传递到前端
@app.route('/api/excel-data')
def get_excel_data():
    """提供Excel数据的API接口"""
    try:
        # 检查Excel文件是否存在
        if not os.path.exists(EXCEL_FILE):
            return jsonify({
                'status': 'error',
                'message': f'未找到Excel文件 {EXCEL_FILE}'
            }), 404

        # 使用pandas读取Excel文件
        # 支持.xlsx和.xls格式
        df = pd.read_excel(EXCEL_FILE)

        # 将数据转换为字典格式
        headers = df.columns.tolist()
        rows = df.values.tolist()

        # 返回JSON格式数据
        return jsonify({
            'status': 'success',
            'data': {
                'headers': headers,
                'rows': rows,
                'sheet_name': 'Sheet1',  # 默认第一个工作表
                'row_count': len(rows),
                'column_count': len(headers)
            }
        })

    except Exception as e:
        return jsonify({
            'status': 'error',
            'message': f'处理Excel文件时出错: {str(e)}'
        }), 500



# 二、教学内容 内容总结
# 课堂内容总结 总结口水稿csv -> excel
# curl "http://localhost:5000/api/content_sumary?video_id=20250807103203"
from modules.excel_column import excel_column_to_txt
from modules.bsd.content_sumary import ClassNoteSummarizer
@app.route('/api/content_sumary')
def content_sumary():

    API_KEY = api_key1  # 请替换为你的实际API密钥
    # 创建总结器实例
    summarizer = ClassNoteSummarizer(api_key=API_KEY)

    # 1. 获取前端传递的videoId
    video_id = request.args.get('video_id')
    if not video_id:
        return jsonify({"error": "缺少视频ID参数：video_id"}), 400

    # 2. 构建CSV文件路径（与video_to_txt接口保持一致的命名规则）
    csv_filename = f"{video_id}_result.csv"
    csv_path = os.path.join(app.config['CSV_FOLDER'], csv_filename)

    # 3. 检查CSV文件是否已存在
    if os.path.exists(csv_path):
        print(f"CSV文件已存在（videoId：{video_id}），直接使用缓存：{csv_path}")
        # 直接使用已存在的CSV文件
        input_file = csv_to_excel(csv_path)
        input_txt_path = excel_column_to_txt(input_file, "内容")
    else:
        print(f"CSV文件不存在（videoId：{video_id}），调用接口生成")
        # 调用视频转CSV接口生成文件
        videos_response = requests.get(
            "http://127.0.0.1:5000/api/video_to_txt",
            params={"video_id": video_id}
        )
        # 处理接口调用错误
        try:
            videos_response.raise_for_status()
        except requests.exceptions.HTTPError as e:
            return jsonify({"error": f"调用视频转文本接口失败：{str(e)}"}), 500

        txt_csv_path = videos_response.json()
        # 检查返回结果是否包含有效路径
        if not txt_csv_path or 'output_file' not in txt_csv_path:
            return jsonify({"error": "视频转文本接口返回格式错误"}), 500

        # 转换为Excel文件
        input_file = csv_to_excel(txt_csv_path['output_file'])
        input_txt_path = excel_column_to_txt(input_file, "内容")


    try:
        # 处理口水稿文件
        # file_path = r".\modules\bsd\draft\mmexport1747634869973_processed_full_transcript.txt"
        file_path = input_txt_path
        response = summarizer.get_result(file_path)["content_summary"]
        print(response)
        result = {"response": response}
        return jsonify(result)

    except Exception as e:
        print(f"处理失败: {str(e)}")
        return jsonify({"result":str(e)})



# 三、计算教学评分
from modules.bsd.calculate_weight import AHPWeightCalculator  # 计算权重
from modules.bsd.calculate_score import ClassroomScorer  # 计算评分
@app.route('/api/calculate_score')
def calculate_score():
    """
    :return:
    {
        "师生情绪得分": 76.54,
        "师生行为得分": 89.63,
        "教学话语得分": 51.94
    }
    """
    # 接收CSV文件路径参数
    teacher_behavior_csv = request.args.get('teacher_behavior_csv')
    discourse_form_csv = request.args.get('discourse_form_csv')
    discourse_function_csv = request.args.get('discourse_function_csv')
    teacher_emotion_csv = request.args.get('teacher_emotion_csv')

    # 检查必要参数
    if not all([teacher_behavior_csv, discourse_form_csv, discourse_function_csv, teacher_emotion_csv]):
        return jsonify({"error": "缺少必要的CSV文件路径参数"}), 400

    # 计算权重
    data_file = r".\modules\bsd\test\ap_test\ap_test_1.json"
    calculator = AHPWeightCalculator(file_path=data_file)
    # 加载数据
    experts_data = calculator.load_data()
    # 处理所有专家数据
    results = calculator.process_all_experts(experts_data)
    # 保存结果
    output_file = calculator.save_results(results)
    print(output_file)

    # 动态构建CSV文件路径字典
    csv_files = {
        '师生行为': teacher_behavior_csv,
        '话语形式': discourse_form_csv,
        '话语功能': discourse_function_csv,
        '师生情绪': teacher_emotion_csv
    }

    weight_file_path = output_file

    try:
        # 创建评分器实例
        scorer = ClassroomScorer(csv_files=csv_files, weight_data=weight_file_path)
        # 打印详细报告
        result = scorer.print_detailed_report()
        print(result)
        return jsonify(result)

    except Exception as e:
        print(f"程序执行错误: {e}")
        return jsonify({"result": str(e)})



# 三、教学评分三角雷达图片
from modules.bsd.generate_radar_chart import RadarChartGenerator
from modules.bsd.calculate_score import ClassroomScorer
@app.route('/api/generate_radar_chart')
def generate_radar_chart():
    """
    主函数，用于打印详细信息并保存图片
    """
    # 计算权重
    data_file = r".\modules\bsd\test\ap_test\ap_test_1.json"
    calculator = AHPWeightCalculator(file_path=data_file)
    # 加载数据
    experts_data = calculator.load_data()
    # 处理所有专家数据
    results = calculator.process_all_experts(experts_data)
    # 保存结果
    output_file = calculator.save_results(results)
    print(output_file)

    # 计算评分
    csv_files = {
        '师生行为': r".\modules\bsd\doc\师生行为.csv",
        '话语形式': r".\modules\bsd\doc\话语形式.csv",
        '话语功能': r".\modules\bsd\doc\话语功能.csv",
        '师生情绪': r".\modules\bsd\doc\师生情绪.csv"
    }
    # weight_file_path = r'.\modules\bsd\result\weight\local_weight_vectors_20250801_115218.json'
    weight_file_path = output_file
    scorer = ClassroomScorer(csv_files=csv_files, weight_file_path=weight_file_path)
    scores = scorer.get_scores()


    save_dir = r".\radar_chart"
    generator = RadarChartGenerator(save_dir=save_dir)
    fig, overall_score, save_path = generator.generate_and_save(scores=scores)
    # 关闭图形以释放内存
    plt.close(fig)


    result = {"雷达图片保存路径":save_path}
    print(result)

    # return jsonify(result)
    return send_file(save_path, mimetype='image/jpeg')



# 三、综合评价
# curl "http://localhost:5000/api/comprehensive_assessment?video_id=20250807103203"  路径参数
from modules.bsd.comprehensive_assessment import ClassAssessor
@app.route('/api/comprehensive_assessment')
def comprehensive_assessment():
    """
    :return:
    {
        "response": "基于教学评估数据分析，本节课整体表现良好，各项指标基本达到教学要求，综合评分72分。从各维度来看，行为维度(89分)表现最为突出，该节课很好地实现了师生互动与教学活动的有序开展；情绪维度(76分)也有较好的表现，课堂氛围积极活跃；能力维度有一定的改进空间，需要加强学生高阶思维能力的培养。  \n\t具体地，该节课中教师通过生活实例导入与数学史料的有机融合，将实物演示、实验操作、动画展示等多种教学方式串联运用，为学生设计了从直观感知到逻辑推理的递进式学习体验。反证法的示范应用是本节课的突出亮点，教师善于通过阶梯式提问引导学生自主构建证明思路，通过折纸实验将抽象的空间关系可视化。定理推导过程中，教师高度专注学生符号语言与图形语言的转化训练，充分体现了数学教学的严谨性，展现了扎实的学科功底。能力维度方面，学生能较好完成基础定理的模仿应用，在例题证明中展现出规范的逻辑表达。  \n\t但对照优质课标准，在思维深度拓展和迁移应用方面仍有提升空间。建议增加开放性探究任务的设计，如让学生自主设计线面垂直的生活实例验证方案，通过实践性作业促进定义理解的深化。此外，课堂中学生主要依赖教师引导发现问题，建议采用\"问题串+思维导图\"的双支架策略，通过预留探究空白时段、设置对比错例辨析环节，鼓励学生提出原创性问题。同时可以建立跨学科联系，如结合物理中的受力分析情境，逐步培养学生的空间想象能力，促进数学建模思维的发展。"
    }
    """
    # 设置你的OpenAI API密钥
    API_KEY = api_key1  # 请替换为你的实际API密钥

    # 接收CSV文件路径参数
    teacher_behavior_csv = request.args.get('teacher_behavior_csv')
    discourse_form_csv = request.args.get('discourse_form_csv')
    discourse_function_csv = request.args.get('discourse_function_csv')
    teacher_emotion_csv = request.args.get('teacher_emotion_csv')

    # 检查必要参数
    if not all([teacher_behavior_csv, discourse_form_csv, discourse_function_csv, teacher_emotion_csv]):
        return jsonify({"error": "缺少必要的CSV文件路径参数"}), 400

    csv_files = {
        '师生行为': teacher_behavior_csv,
        '话语形式': discourse_form_csv,
        '话语功能': discourse_function_csv,
        '师生情绪': teacher_emotion_csv
    }
    # 计算权重
    data_file = r".\modules\bsd\test\ap_test\ap_test_1.json"
    calculator = AHPWeightCalculator(file_path=data_file)
    # 加载数据
    experts_data = calculator.load_data()
    # 处理所有专家数据
    results = calculator.process_all_experts(experts_data)
    # 保存结果
    output_file = calculator.save_results(results)
    print(output_file)

    # weight_file_path = r'.\modules\bsd\result\weight\local_weight_vectors_20250801_115218.json'
    weight_file_path = output_file

##################
    # 1. 获取前端传递的videoId
    video_id = request.args.get('video_id')
    if not video_id:
        return jsonify({"error": "缺少视频ID参数：video_id"}), 400

    # 2. 构建CSV文件路径（与video_to_txt接口保持一致的命名规则）
    csv_filename = f"{video_id}_result.csv"
    csv_path = os.path.join(app.config['CSV_FOLDER'], csv_filename)

    # 3. 检查CSV文件是否已存在
    if os.path.exists(csv_path):
        print(f"CSV文件已存在（videoId：{video_id}），直接使用缓存：{csv_path}")
        # 直接使用已存在的CSV文件
        input_file = csv_to_excel(csv_path)
        input_txt_path = excel_column_to_txt(input_file,"内容")
        file_path1 = input_txt_path
    else:
        print(f"CSV文件不存在（videoId：{video_id}），调用接口生成")
        # 调用视频转CSV接口生成文件
        videos_response = requests.get(
            "http://127.0.0.1:5000/api/video_to_txt",
            params={"video_id": video_id}
        )
        # 处理接口调用错误
        try:
            videos_response.raise_for_status()
        except requests.exceptions.HTTPError as e:
            return jsonify({"error": f"调用视频转文本接口失败：{str(e)}"}), 500

        txt_csv_path = videos_response.json()
        # 检查返回结果是否包含有效路径
        if not txt_csv_path or 'output_file' not in txt_csv_path:
            return jsonify({"error": "视频转文本接口返回格式错误"}), 500
        # 转换为Excel文件
        print(txt_csv_path['output_file'])
        input_file = csv_to_excel(txt_csv_path['output_file'])
        input_txt_path = excel_column_to_txt(input_file,"内容")
        file_path1 = input_txt_path


    # 创建总结器实例
    assessor = ClassAssessor(api_key=API_KEY,weight_file_path=weight_file_path,csv_files=csv_files,file_path1=file_path1)

    try:
        # 处理口水稿文件
        response = assessor.assess_content()["comprehensive_assessment"]
        print(response)
        return jsonify({"response":response})
    except Exception as e:
        print(f"处理失败: {str(e)}")
        return jsonify({"result": str(e)})



# 五、话语功能
# 知识理解、个人表达、表达交流、实践应用、创造迁移、数据解读
# curl "http://localhost:5000/api/discourse?video_id=20250807103203"
from modules.discourse_analyzer import DiscourseAnalyzer
@app.route('/api/discourse', methods=['GET'])
def discourse():
    # 1. 获取前端传递的videoId
    video_id = request.args.get('video_id')
    if not video_id:
        return jsonify({"error": "缺少视频ID参数：video_id"}), 400

    # 2. 构建CSV文件路径（与video_to_txt接口保持一致的命名规则）
    csv_filename = f"{video_id}_result.csv"
    csv_path = os.path.join(app.config['CSV_FOLDER'], csv_filename)

    # 3. 检查CSV文件是否已存在
    if os.path.exists(csv_path):
        print(f"CSV文件已存在（videoId：{video_id}），直接使用缓存：{csv_path}")
        # 直接使用已存在的CSV文件
        input_file = csv_to_excel(csv_path)
    else:
        print(f"CSV文件不存在（videoId：{video_id}），调用接口生成")
        # 调用视频转CSV接口生成文件
        videos_response = requests.get(
            "http://127.0.0.1:5000/api/video_to_txt",
            params={"video_id": video_id}
        )
        # 处理接口调用错误
        try:
            videos_response.raise_for_status()
        except requests.exceptions.HTTPError as e:
            return jsonify({"error": f"调用视频转文本接口失败：{str(e)}"}), 500

        txt_csv_path = videos_response.json()
        # 检查返回结果是否包含有效路径
        if not txt_csv_path or 'output_file' not in txt_csv_path:
            return jsonify({"error": "视频转文本接口返回格式错误"}), 500

        # 转换为Excel文件
        input_file = csv_to_excel(txt_csv_path['output_file'])

    # 4. 执行分析逻辑（原有逻辑不变）
    analyzer = DiscourseAnalyzer(
        api_key=api_key1,
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        excel_path=input_file,
        output_dir="./分析结果"
    )

    try:
        results = analyzer.analyze()
    except Exception as e:
        return jsonify({"error": f"分析过程出错：{str(e)}"}), 500

    return jsonify(results)



# 五、话语形式
# 陈述、提问、回答、反馈、管理、数据解读
# curl "http://localhost:5000/api/classroom?video_id=20250807103203"
# 调用视频转文本接口
import requests
from modules.ClassRoom import ClassroomDialogueAnalyzer
from modules.csv_to_json import csv_to_json
from modules.csv_to_excel import csv_to_excel
@app.route('/api/classroom')
def classroom():
    """
    分析结果文件:
        classified_file: .\分析结果\classified_dialogues_20250806_144309.csv
        summary_csv: .\分析结果\discourse_summary_20250806_144309.csv
        analysis_json: .\分析结果\discourse_analysis_20250806_144309.json
    :return:
    {
          "analysis_json": {
            "discourse_form": {
              "classifications": [
                {
                  "precent": "2.86%",
                  "primary_category_name": "陈述"
                },
                {
                  "precent": "24.29%",
                  "primary_category_name": "提问",
                  "secondary_classifications": [
                    {
                      "precent": "19.12%",
                      "secondary_category_name": "面向群体"
                    },
                    {
                      "precent": "5.88%",
                      "secondary_category_name": "面向个体"
                    }
                  ]
                },
                {
                  "precent": "35.24%",
                  "primary_category_name": "回答",
                  "secondary_classifications": [
                    {
                      "precent": "25.49%",
                      "secondary_category_name": "群体回答"
                    },
                    {
                      "precent": "10.78%",
                      "secondary_category_name": "个体回答"
                    }
                  ]
                },
                {
                  "precent": "29.52%",
                  "primary_category_name": "反馈",
                  "secondary_classifications": [
                    {
                      "precent": "4.41%",
                      "secondary_category_name": "复述"
                    },
                    {
                      "precent": "14.71%",
                      "secondary_category_name": "深化"
                    },
                    {
                      "precent": "1.47%",
                      "secondary_category_name": "拓展"
                    },
                    {
                      "precent": "9.80%",
                      "secondary_category_name": "评价"
                    }
                  ]
                },
                {
                  "precent": "8.10%",
                  "primary_category_name": "管理",
                  "secondary_classifications": [
                    {
                      "precent": "2.94%",
                      "secondary_category_name": "发布指令"
                    },
                    {
                      "precent": "5.39%",
                      "secondary_category_name": "学习指引"
                    }
                  ]
                }
              ],
              "summary": "### 1. 一级指标和二级指标的差异分析\n\n#### 一级指标差异：\n- **陈述**：当前课程（2.86%）显著低于优质课基准（12%），说明教师讲解时间不足。\n- **提问**：当前课程（24.29%）高于优质课基准（14%），提问频率较高。\n- **回答**：当前课程（35.24%）与优质课基准（34%）接近，回答比例合理。\n- **反馈**：当前课程（29.52%）低于优质课基准（33%），反馈质量可能不足。\n- **管理**：当前课程（8.10%）与优质课基准（7%）接近，课堂管理时间合理。\n\n#### 二级指标差异：\n- **面向群体提问**：当前课程（19.12%）高于优质课基准（11%），群体提问较多。\n- **面向个体提问**：当前课程（5.88%）与基准（5%）接近，个体提问合理。\n- **群体回答**：当前课程（25.49%）高于基准（16%），学生群体回答较多。\n- **个体回答**：当前课程（10.78%）显著低于基准（23%），个体回答机会不足。\n- **复述反馈**：当前课程（4.41%）低于基准（6%），复述式反馈较少。\n- **深化反馈**：当前课程（14.71%）低于基准（19%），深度反馈不足。\n- **拓展反馈**：当前课程（1.47%）显著低于基准（6%），知识拓展不足。\n- **评价反馈**：当前课程（9.8%）略高于基准（7%），评价反馈较多。\n- **发布指令**和**学习指引**：与基准接近，课堂管理行为合理。\n\n---\n\n### 2. 关键差异及对应的二级指标表现\n\n#### 关键差异：\n- **陈述不足**：教师讲解时间过少（2.86% vs. 12%），可能导致知识传递不充分。\n- **提问与回答失衡**：\n  - 提问过多（24.29% vs. 14%），尤其是面向群体提问（19.12% vs. 11%）。\n  - 个体回答机会不足（10.78% vs. 23%），学生参与深度不够。\n- **反馈质量低**：\n  - 复述（4.41% vs. 6%）、深化（14.71% vs. 19%）和拓展（1.47% vs. 6%）均不足，反馈缺乏深度和广度。\n\n#### 对应二级指标：\n- 陈述不足 → 无直接二级指标，需增加教师讲解时间。\n- 群体提问过多 → 面向群体提问比例高。\n- 个体回答不足 → 个体回答比例低。\n- 反馈质量低 → 复述、深化、拓展反馈比例低。\n\n---\n\n### 3. 改进建议（基于教育学理论）\n\n#### （1）优化提问策略（基于布鲁姆分类法）\n- **减少群体提问**：避免低效的集体回答，增加**高阶提问**（如分析、评价类问题）。\n- **增加个体提问**：通过点名或随机抽答（如“抽签棒”策略），确保每个学生都有深度参与机会。\n\n#### （2）提升反馈质量（基于维果茨基“最近发展区”理论）\n- **深化反馈**：针对学生回答提出追问（如“为什么这样认为？”），促进思维深化。\n- **拓展反馈**：联系实际或跨学科内容（如“这个现象在历史中如何体现？”），拓宽知识面。\n- **减少简单复述**：避免重复学生答案，改为提炼或重构（如“你的意思是…对吗？”）。\n\n#### （3）平衡话语结构（基于IRF模型改进）\n- **增加陈述时间**：教师需清晰讲解核心概念（如通过“直接教学法”），弥补知识缺口。\n- **调整回答比例**：减少群体回答，通过“思考-配对-分享”（Think-Pair-Share）增加个体回答机会。\n\n#### （4）强化评价反馈（基于形成性评价理论）\n- **具体化评价**：避免笼统表扬（如“很好”），改为针对性反馈（如“你用了对比方法，逻辑清晰”）。\n- **学生互评**：引入同伴反馈（如“两星一愿”策略），提升反馈多样性。\n\n---\n\n### 4. 整体课堂话语形式表现总结\n\n当前课堂呈现**“高提问、低陈述、浅反馈”**的特点：\n- **优势**：提问活跃（24.29%）、管理得当（8.10%），课堂互动基础较好。\n- **不足**：\n  - 教师讲解（2.86%）和深度反馈（深化+拓展仅16.18%）不足，影响知识建构。\n  - 群体回答过多（25.49%），个体思维训练不足（个体回答仅10.78%）。\n- **改进方向**：减少低效群体互动，增加深度讲解与反馈，平衡“教师主导”与“学生中心”的关系。"
            }
          },
          "summary_csv": [
            {
              "一级指标": "陈述",
              "二级指标": "-",
              "优质课": "12%",
              "占比": "2.86%",
              "总计（次）": "210",
              "汇总": "2.86%",
              "频次（次）": "6",
              "﻿维度": "师生话语形式"
            },
            {
              "一级指标": "提问",
              "二级指标": "面向群体",
              "优质课": "14%",
              "占比": "18.57%",
              "总计（次）": "210",
              "汇总": "24.29%",
              "频次（次）": "39",
              "﻿维度": "师生话语形式"
            },
            {
              "一级指标": "",
              "二级指标": "面向个体",
              "优质课": "",
              "占比": "5.71%",
              "总计（次）": "210",
              "汇总": "",
              "频次（次）": "12",
              "﻿维度": ""
            },
            {
              "一级指标": "回答",
              "二级指标": "群体回答",
              "优质课": "34%",
              "占比": "24.76%",
              "总计（次）": "210",
              "汇总": "35.24%",
              "频次（次）": "52",
              "﻿维度": "师生话语形式"
            },
            {
              "一级指标": "",
              "二级指标": "个体回答",
              "优质课": "",
              "占比": "10.48%",
              "总计（次）": "210",
              "汇总": "",
              "频次（次）": "22",
              "﻿维度": ""
            },
            {
              "一级指标": "反馈",
              "二级指标": "复述",
              "优质课": "33%",
              "占比": "4.29%",
              "总计（次）": "210",
              "汇总": "29.52%",
              "频次（次）": "9",
              "﻿维度": "师生话语形式"
            },
            {
              "一级指标": "",
              "二级指标": "深化",
              "优质课": "",
              "占比": "14.29%",
              "总计（次）": "210",
              "汇总": "",
              "频次（次）": "30",
              "﻿维度": ""
            },
            {
              "一级指标": "",
              "二级指标": "拓展",
              "优质课": "",
              "占比": "1.43%",
              "总计（次）": "210",
              "汇总": "",
              "频次（次）": "3",
              "﻿维度": ""
            },
            {
              "一级指标": "",
              "二级指标": "评价",
              "优质课": "",
              "占比": "9.52%",
              "总计（次）": "210",
              "汇总": "",
              "频次（次）": "20",
              "﻿维度": ""
            },
            {
              "一级指标": "管理",
              "二级指标": "发布指令",
              "优质课": "7%",
              "占比": "2.86%",
              "总计（次）": "210",
              "汇总": "8.10%",
              "频次（次）": "6",
              "﻿维度": "师生话语形式"
            },
            {
              "一级指标": "",
              "二级指标": "学习指引",
              "优质课": "",
              "占比": "5.24%",
              "总计（次）": "210",
              "汇总": "",
              "频次（次）": "11",
              "﻿维度": ""
            }
          ]
        }
    """
    # 配置参数
    API_KEY = api_key1
    BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    # input_file = r".\编码结果表格.xlsx"
    OUTPUT_DIR = r".\分析结果"


    # 1. 获取前端传递的videoId
    video_id = request.args.get('video_id')
    if not video_id:
        return jsonify({"error": "缺少视频ID参数：video_id"}), 400

    # 2. 构建CSV文件路径（与video_to_txt接口保持一致的命名规则）
    csv_filename = f"{video_id}_result.csv"
    csv_path = os.path.join(app.config['CSV_FOLDER'], csv_filename)

    # 3. 检查CSV文件是否已存在
    if os.path.exists(csv_path):
        print(f"CSV文件已存在（videoId：{video_id}），直接使用缓存：{csv_path}")
        # 直接使用已存在的CSV文件
        input_file = csv_to_excel(csv_path)
    else:
        print(f"CSV文件不存在（videoId：{video_id}），调用接口生成")
        # 调用视频转CSV接口生成文件
        videos_response = requests.get(
            "http://127.0.0.1:5000/api/video_to_txt",
            params={"video_id": video_id}
        )
        # 处理接口调用错误
        try:
            videos_response.raise_for_status()
        except requests.exceptions.HTTPError as e:
            return jsonify({"error": f"调用视频转文本接口失败：{str(e)}"}), 500

        txt_csv_path = videos_response.json()
        # 检查返回结果是否包含有效路径
        if not txt_csv_path or 'output_file' not in txt_csv_path:
            return jsonify({"error": "视频转文本接口返回格式错误"}), 500
        # 转换为Excel文件
        input_file = csv_to_excel(txt_csv_path['output_file'])


    # 创建分析器实例并执行分析
    analyzer = ClassroomDialogueAnalyzer(
        api_key=API_KEY,
        base_url=BASE_URL,
        input_file=input_file,
        output_dir=OUTPUT_DIR
    )

    results = analyzer.run_analysis()

    print("\n分析结果文件:")
    for key, path in results.items():
        print(f"{key}: {path}")

    summary_csv = csv_to_json(results['summary_csv'])
    with open(results['analysis_json'], 'r', encoding='utf-8') as f:
        analysis_json = json.load(f)
    # analysis_json = json.load(results['analysis_json'])
    result = {"summary_csv":summary_csv,"analysis_json":analysis_json}
    return jsonify(result)


# 五、其他话语分析
# 语速、关键词、口头语、违规语、数据解读
# curl "http://localhost:5000/api/other_discourse_get?video_id=20250807103203"
import modules.other_discourse as od
@app.route('/api/other_discourse_get')
def other_discourse_get():
    """
    json格式字符串：
    speak_speed: 按顺序，课堂每一分钟的教师发言字数
    proportion: 学生发言在课堂中的占比
    keywords: 课堂关键字 - 频次
    orals: 课堂教师口头用语 - 频次
    forbidden: 违禁词
    conclusion: 结论
    :return:
    {
      "other_discourse_analysis": {
        "speak_speed": [
          222, 74, 148, 185, 37, 74, 163, 228, 76, 124, 175, 66, 187, 52, 27, 149, 169, 146, 157, 179, 68, 105, 211, 202, 193, 63, 32, 48, 36, 76, 71, 238, 211, 123, 179, 15, 26, 27, 127, 160, 30, 127, 126, 82, 175, 198
        ],
        "proportion": "18.31%",
        "keywords": {
          "直线": 25,
          "平面": 18,
          "垂直": 16,
          "定义": 8,
          "相交": 6,
          "旗杆": 5,
          "地面": 5,
          "判定": 5,
          "符号": 4,
          "语言": 4
        },
        "orals": {
          "大家": 12,
          "我们": 10,
          "什么": 9,
          "那么": 8,
          "一个": 6,
          "这个": 6,
          "可以": 5,
          "所以": 5,
          "就是": 5,
          "两条": 5
        },
        "forbidden": [],
        "conclusion": "对该节课的话语进行分析后可见，该节课教师语速波动较大，既有快速和中速的部分，也有较多慢速甚至极慢速的情况。学生发言占比为18.31%，相对较低，可能表明课堂以教师讲授为主。关键词中“直线”和“平面”出现频率最高，表明这是本节课的核心内容。口头语中“大家”和“我们”使用较多，有助于拉近师生距离。未检测到违规语的使用。整体来看，课堂内容围绕直线与平面的垂直关系展开，教师通过多种方法和实例进行讲解，学生参与度有待提高。"
      }
    }
    """

    # 1. 获取前端传递的videoId
    video_id = request.args.get('video_id')
    if not video_id:
        return jsonify({"error": "缺少视频ID参数：video_id"}), 400

    # 2. 构建CSV文件路径（与video_to_txt接口保持一致的命名规则）
    csv_filename = f"{video_id}_result.csv"
    csv_path = os.path.join(app.config['CSV_FOLDER'], csv_filename)

    # 3. 检查CSV文件是否已存在
    if os.path.exists(csv_path):
        print(f"CSV文件已存在（videoId：{video_id}），直接使用缓存：{csv_path}")
        # 直接使用已存在的CSV文件
        input_file = csv_path
    else:
        print(f"CSV文件不存在（videoId：{video_id}），调用接口生成")
        # 调用视频转CSV接口生成文件
        videos_response = requests.get(
            "http://127.0.0.1:5000/api/video_to_txt",
            params={"video_id": video_id}
        )
        # 处理接口调用错误
        try:
            videos_response.raise_for_status()
        except requests.exceptions.HTTPError as e:
            return jsonify({"error": f"调用视频转文本接口失败：{str(e)}"}), 500

        txt_csv_path = videos_response.json()
        # 检查返回结果是否包含有效路径
        if not txt_csv_path or 'output_file' not in txt_csv_path:
            return jsonify({"error": "视频转文本接口返回格式错误"}), 500
        # 得到CSV文件
        input_file = txt_csv_path['output_file']


    # r'D:\soft\pycharm\code\pythonProject\1_10bsd项目\1_整体接口\mmexport1747634869973_fix.csv',
    result = od.other_discourse_get(
        input_file,
        os.environ.get("DASHSCOPE_API_KEY", ""))

    print(result)
    results = {"results":result}
    return jsonify(results)



# 五、师生话语分析（整合结果）
# http://127.0.0.1:5000/api/discourse_analysis?video_id=20250815203212
from modules.src.discourse_form import ClassroomDialogueAnalyzer111
from modules.src.discourse_function import DiscourseAnalyzer111
from modules.src.other_discourse.AiAnalyze import other_discourse_get
@app.route('/api/discourse_analysis')
def discourse_analysis():

    # 1. 获取前端传递的videoId
    video_id = request.args.get('video_id')
    if not video_id:
        return jsonify({"error": "缺少视频ID参数：video_id"}), 400

    # 2. 构建CSV文件路径（与video_to_txt接口保持一致的命名规则）
    csv_filename = f"{video_id}_result.csv"
    csv_path = os.path.join(app.config['CSV_FOLDER'], csv_filename)

    # 3. 检查CSV文件是否已存在
    if os.path.exists(csv_path):
        print(f"CSV文件已存在（videoId：{video_id}），直接使用缓存：{csv_path}")
        # 直接使用已存在的CSV文件
        INPUT_FILE = csv_path
    else:
        print(f"CSV文件不存在（videoId：{video_id}），调用接口生成")
        # 调用视频转CSV接口生成文件
        videos_response = requests.get(
            "http://127.0.0.1:5000/api/video_to_txt",
            params={"video_id": video_id}
        )
        # 处理接口调用错误
        try:
            videos_response.raise_for_status()
        except requests.exceptions.HTTPError as e:
            return jsonify({"error": f"调用视频转文本接口失败：{str(e)}"}), 500

        txt_csv_path = videos_response.json()
        # 检查返回结果是否包含有效路径
        if not txt_csv_path or 'output_file' not in txt_csv_path:
            return jsonify({"error": "视频转文本接口返回格式错误"}), 500
        # 得到CSV文件
        INPUT_FILE = txt_csv_path['output_file']



    API_KEY = api_key1
    # INPUT_FILE = r"D:\soft\pycharm\code\pythonProject\1_10bsd项目\1_整体接口\modules\result\20250730184852_课堂视频_processed_sentences.csv"
    OUTPUT_DIR1 = r".\话语形式分析结果"
    OUTPUT_DIR2 = r".\话语功能分析结果"
    # OUTPUT_DIR3 = r".\其他话语分析结果"

    # 话语形式分析
    current_time = datetime.now()
    time_str1 = current_time.strftime("%Y-%m-%d %H:%M:%S")
    discourse_form = ClassroomDialogueAnalyzer111(
        api_key=API_KEY,
        input_file=INPUT_FILE,
        output_dir=OUTPUT_DIR1,
        time_stamp = video_id
    )

    discourse_form_results, discourse_form_json = discourse_form.run_analysis()

    current_time = datetime.now()
    time_str2 = current_time.strftime("%Y-%m-%d %H:%M:%S")

    print("\n话语形式分析结果文件:")
    print("话语形式_分类对话",discourse_form_results["classified_file"])
    print("话语形式_总结",discourse_form_results["summary_csv"])
    print("话语形式_返回文本",discourse_form_results["analysis_json"])

    for key, path in discourse_form_results.items():
        print(f"{key}: {path}")

        # classified_file: .\话语形式分析结果\话语形式_分类对话_20250821_214019.csv
        # summary_csv: .\话语形式分析结果\话语形式_总结_20250821_214019.csv
        # analysis_json: .\话语形式分析结果\话语形式_返回文本_20250821_214019.json
    print("\n=== 话语形式分析结果 ===")
    print(discourse_form_json)

    # 话语功能分析
    current_time = datetime.now()
    time_str3 = current_time.strftime("%Y-%m-%d %H:%M:%S")

    discourse_function = DiscourseAnalyzer111(
        api_key=API_KEY,
        csv_path=INPUT_FILE,
        output_dir=OUTPUT_DIR2,
        time_stamp=video_id
    )
    discourse_function_results = discourse_function.analyze()
    current_time = datetime.now()
    time_str4 = current_time.strftime("%Y-%m-%d %H:%M:%S")
    print("分类后文本：",discourse_function_results['a1'])
    print("分类结果汇总：",discourse_function_results['a2'])
    print("返回文本：",discourse_function_results['a3'])
    #     print(results["a1"])  # 分类后文本 _20250821_095304.txt
    #     print(results["a2"])  # 分类结果汇总_20250821_095304.csv
    #     print(results["a3"])  # 返回文本_20250821_095304.json
    print("\n=== 话语功能分析结果 ===")
    print(discourse_function_results["discourse_form"])

    # 其他话语分析
    current_time = datetime.now()
    time_str5 = current_time.strftime("%Y-%m-%d %H:%M:%S")
    other_discourse_result = other_discourse_get(
        api_key=API_KEY,
        path=INPUT_FILE,
    )
    current_time = datetime.now()
    time_str6 = current_time.strftime("%Y-%m-%d %H:%M:%S")
    print("\n=== 其他话语分析结果 ===")
    print(other_discourse_result)


    result = {
              "话语形式分析结果":discourse_form_json,
              "话语功能分析结果":discourse_function_results["discourse_form"],
              "其他话语分析结果":other_discourse_result,
              "话语形式分析开始时间":time_str1,
              "话语形式分析结束时间":time_str2,
              "话语功能分析开始时间":time_str3,
              "话语功能分析结束时间":time_str4,
              "其他话语分析开始时间":time_str5,
              "其他话语分析结束时间":time_str6
              }
    csv_data = {
        "话语形式csv":discourse_form_results["summary_csv"],
        "话语功能csv":discourse_function_results['a2']
    }
    return jsonify({
        "result":result,
        'csv_data':csv_data
        })
    # print("话语形式_分类对话",discourse_form_results["classified_file"])
    # print("话语形式_总结",discourse_form_results["summary_csv"])
    # print("话语形式_返回文本",discourse_form_results["analysis_json"])

    # print("分类后文本：",discourse_function_results['a1'])
    # print("分类结果汇总：",discourse_function_results['a2'])
    # print("返回文本：",discourse_function_results['a3'])



# 五个时间段
import unicodedata
from openai import OpenAI

ALLOWED_CSV_ROOT = "./csv_results"  # 允许访问的CSV根目录
TARGET_SEGMENTS = [
    "新课导入",
    "探究问题",
    "合作学习与汇报",
    "拓展讨论与作业布置",
    "课后探究与作业选择"
]
EXPECTED_COLUMNS = ["时间", "角色", "内容"]  # 预期的列名

def clean_column_name(col_name: str) -> str:
    """
    清洗列名：去除不可见字符，标准化格式
    :param col_name: 原始列名
    :return: 清洗后的列名
    """
    if not col_name:
        return ""

    # 1. 去除前后空格、制表符
    cleaned = col_name.strip(" \t")

    # 2. 去除换行符、回车符
    cleaned = cleaned.replace("\n", "").replace("\r", "")

    # 3. 过滤Unicode控制字符（保留可打印字符）
    # 原理：通过unicodedata.category判断字符类型，去除"Cc"（控制字符）和"Cf"（格式字符）
    cleaned = "".join(
        char for char in cleaned
        if unicodedata.category(char) not in ("Cc", "Cf")
    )

    # 4. 全角空格转半角空格，再去除空格（避免"时 间"这类带空格的列名）
    cleaned = cleaned.replace("　", " ").replace(" ", "")

    # 5. 去除特殊字符（如全角标点、符号，按需调整）
    cleaned = re.sub(r"[^\u4e00-\u9fa5a-zA-Z0-9]", "", cleaned)

    return cleaned
def validate_file_path(file_path: str) -> tuple[bool, str]:
    """验证文件路径合法性（复用原有逻辑）"""
    try:
        abs_file_path = os.path.abspath(file_path)
        abs_allowed_root = os.path.abspath(ALLOWED_CSV_ROOT)

        if not abs_file_path.startswith(abs_allowed_root + os.sep):
            return False, f"路径不允许：仅支持 {ALLOWED_CSV_ROOT} 目录下的文件"
        if not os.path.exists(abs_file_path):
            return False, f"文件不存在：{abs_file_path}"
        if not os.path.isfile(abs_file_path):
            return False, f"不是文件：{abs_file_path}"
        if not abs_file_path.endswith(".csv"):
            return False, "文件格式错误：仅支持CSV文件"
        if not os.access(abs_file_path, os.R_OK):
            return False, f"文件不可读：{abs_file_path}（检查权限）"

        return True, abs_file_path
    except Exception as e:
        return False, f"路径验证失败：{str(e)}"
def read_and_parse_csv(abs_file_path: str) -> tuple[str | None, str]:
    """
    读取CSV并解析：新增列名清洗步骤
    :param abs_file_path: CSV绝对路径
    :return: (格式化文本/None, 错误信息)
    """
    try:
        # 尝试utf-8编码读取
        try:
            with open(abs_file_path, "r", encoding="utf-8") as f:
                # 先读取第一行获取原始列名（不直接用DictReader，便于清洗）
                first_line = f.readline()
                if not first_line:
                    return None, "CSV文件为空"

                # 解析原始列名（支持逗号分隔）
                raw_columns = [col.strip() for col in first_line.split(",")]
                # 清洗列名
                cleaned_columns = [clean_column_name(col) for col in raw_columns]

                # 调试日志：打印清洗前后的列名（开发环境可开启）
                app.logger.debug(f"原始列名：{raw_columns}")
                app.logger.debug(f"清洗后列名：{cleaned_columns}")

                # 校验清洗后的列名是否匹配预期
                if sorted(cleaned_columns) != sorted(EXPECTED_COLUMNS):
                    return None, f"CSV列名不匹配：预期{EXPECTED_COLUMNS}，实际清洗后为{cleaned_columns}（可能存在不可见字符）"

                # 重新定位文件指针，用DictReader读取数据（指定清洗后的列名）
                f.seek(0)
                reader = csv.DictReader(f, fieldnames=EXPECTED_COLUMNS)
                next(reader)  # 跳过第一行（已解析列名）
                rows = [row for row in reader if any(row.values())]  # 过滤空行

        except UnicodeDecodeError:
            # fallback到gbk编码（同上逻辑）
            with open(abs_file_path, "r", encoding="gbk") as f:
                first_line = f.readline()
                if not first_line:
                    return None, "CSV文件为空"

                raw_columns = [col.strip() for col in first_line.split(",")]
                cleaned_columns = [clean_column_name(col) for col in raw_columns]

                app.logger.debug(f"原始列名（gbk）：{raw_columns}")
                app.logger.debug(f"清洗后列名（gbk）：{cleaned_columns}")

                if sorted(cleaned_columns) != sorted(EXPECTED_COLUMNS):
                    return None, f"CSV列名不匹配：预期{EXPECTED_COLUMNS}，实际清洗后为{cleaned_columns}（可能存在不可见字符）"

                f.seek(0)
                reader = csv.DictReader(f, fieldnames=EXPECTED_COLUMNS)
                next(reader)
                rows = [row for row in reader if any(row.values())]

        # 格式化内容（按时间排序）
        formatted_content = "视频文本内容（按时间排序）：\n"
        for row in rows:
            # 确保时间、角色、内容字段不为空（避免脏数据）
            time = row["时间"].strip() if row["时间"] else "未知时间"
            role = row["角色"].strip() if row["角色"] else "未知角色"
            content = row["内容"].strip() if row["内容"] else "无内容"
            formatted_content += f"时间：{time} | 角色：{role} | 内容：{content}\n"

        return formatted_content, ""

    except Exception as e:
        return None, f"CSV处理失败：{str(e)}"


def call_qwen_model(api_key: str, csv_content: str) -> dict:
    """
    调用Qwen模型并增强结果清洗，确保返回格式统一、可直接使用的数据

    :param api_key: 阿里云百炼API密钥
    :param csv_content: 格式化的CSV内容
    :return: 清洗后的教学环节-时间段字典，保证键值对规范
    """
    # 初始化返回结果模板（默认值为"无"，确保键完整）
    result_template = {seg: "无" for seg in TARGET_SEGMENTS}

    try:
        # 初始化模型客户端
        client = OpenAI(
            api_key=api_key,
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        )
    except Exception as e:
        error_msg = f"客户端初始化失败：{str(e)}"
        return {**result_template, "error": error_msg}  # 保留完整结构，新增错误信息

    # 优化Prompt，增加格式约束的严格性
    prompt = f"""
    任务：从以下视频文本中提取5个教学环节的精确时间段。
    必须提取的环节：{', '.join(TARGET_SEGMENTS)}

    格式要求：
    1. 时间段格式必须为"开始时间-结束时间"，例如"0:04-0:56"或"1:20:30-1:45:20"
    2. 若环节不存在，必须明确填写"无"
    3. 时间必须从提供的文本中提取，不得虚构
    4. 仅返回JSON格式，且只能包含上述5个环节作为键，不允许额外字段
    5. 禁止任何注释、解释或多余文字，输出即JSON

    视频文本内容：
    {csv_content}
    """

    try:
        # 调用模型
        completion = client.chat.completions.create(
            model="qwen-plus",
            messages=[
                {"role": "system", "content": "你是严格的教学环节分析工具，仅返回符合格式的JSON结果。"},
                {"role": "user", "content": prompt}
            ],
            extra_body={"enable_thinking": False},
            temperature=0.1,  # 进一步降低随机性，提高格式稳定性
            timeout=30  # 设置超时时间，避免长期阻塞
        )

        # 获取并预处理模型返回内容
        raw_response = completion.choices[0].message.content.strip()

        # 清洗原始响应：去除可能的首尾非JSON字符（如引号、注释）
        cleaned_response = raw_response
        if cleaned_response.startswith('```json'):
            cleaned_response = cleaned_response[7:]
        if cleaned_response.endswith('```'):
            cleaned_response = cleaned_response[:-3]
        cleaned_response = cleaned_response.strip()

        # 解析JSON并验证结构
        try:
            model_result = json.loads(cleaned_response)

            # 1. 过滤冗余字段：只保留目标环节
            filtered_result = {
                seg: model_result.get(seg, "无")
                for seg in TARGET_SEGMENTS
            }

            # 2. 标准化时间段格式
            time_pattern = re.compile(
                r'^(\d+:\d+|\d+:\d+:\d+)-(\d+:\d+|\d+:\d+:\d+)$'  # 匹配分:秒或时:分:秒格式
            )
            for seg, time_str in filtered_result.items():
                # 处理非"无"的情况
                if time_str != "无":
                    # 验证时间格式
                    if not time_pattern.match(time_str):
                        filtered_result[seg] = f"格式错误: {time_str}"
                    else:
                        # 进一步验证时间逻辑（开始时间 <= 结束时间）
                        start, end = time_str.split('-')
                        if not is_valid_time_order(start, end):
                            filtered_result[seg] = f"时间顺序错误: {time_str}"

            return filtered_result

        except json.JSONDecodeError as e:
            # JSON解析失败时，保留原始响应便于调试
            return {**result_template, "error": f"JSON解析失败: {str(e)}", "raw_response": raw_response[:100]}

    except Exception as e:
        # 模型调用异常处理
        return {**result_template, "error": f"模型调用失败: {str(e)}"}
def is_valid_time_order(start_time: str, end_time: str) -> bool:
    """
    验证开始时间是否早于结束时间

    :param start_time: 开始时间字符串（如"0:04"或"1:20:30"）
    :param end_time: 结束时间字符串（如"0:56"或"1:45:20"）
    :return: 时间顺序是否有效
    """
    try:
        # 转换为秒数进行比较
        start_seconds = time_to_seconds(start_time)
        end_seconds = time_to_seconds(end_time)
        return start_seconds <= end_seconds
    except ValueError:
        return False
def time_to_seconds(time_str: str) -> int:
    """
    将时间字符串转换为总秒数，支持"分:秒"或"时:分:秒"格式

    :param time_str: 时间字符串
    :return: 总秒数
    :raises ValueError: 格式错误时抛出异常
    """
    parts = list(map(int, time_str.split(':')))
    if len(parts) == 2:  # 分:秒
        return parts[0] * 60 + parts[1]
    elif len(parts) == 3:  # 时:分:秒
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    else:
        raise ValueError(f"无效的时间格式: {time_str}")


@app.route("/api/analyze-teaching-segments", methods=["GET"])
def analyze_teaching_segments():
    """
    教学环节分析接口（GET请求+列名清洗）
    URL参数：api_key（必填）、file_path（必填）
    示例：http://127.0.0.1:5000/api/analyze-teaching-segments?api_key=sk-xxx&file_path=./allowed_csvs/video.csv
    """
    # 1. 获取前端传递的videoId
    video_id = request.args.get('video_id')
    if not video_id:
        return jsonify({"error": "缺少视频ID参数：video_id"}), 400

    # 2. 构建CSV文件路径（与video_to_txt接口保持一致的命名规则）
    csv_filename = f"{video_id}_result.csv"
    csv_path = os.path.join(app.config['CSV_FOLDER'], csv_filename)

    # 3. 检查CSV文件是否已存在
    if os.path.exists(csv_path):
        print(f"CSV文件已存在（videoId：{video_id}），直接使用缓存：{csv_path}")
        # 直接使用已存在的CSV文件
        input_file = csv_path
    else:
        print(f"CSV文件不存在（videoId：{video_id}），调用接口生成")
        # 调用视频转CSV接口生成文件
        videos_response = requests.get(
            "http://127.0.0.1:5000/api/video_to_txt",
            params={"video_id": video_id}
        )
        # 处理接口调用错误
        try:
            videos_response.raise_for_status()
        except requests.exceptions.HTTPError as e:
            return jsonify({"error": f"调用视频转文本接口失败：{str(e)}"}), 500

        txt_csv_path = videos_response.json()
        # 检查返回结果是否包含有效路径
        if not txt_csv_path or 'output_file' not in txt_csv_path:
            return jsonify({"error": "视频转文本接口返回格式错误"}), 500

        input_file = txt_csv_path['output_file']

    # 1. 校验URL参数
    api_key = api_key1
    file_path = input_file

    # 2. 验证文件路径
    is_valid_path, path_msg = validate_file_path(file_path)
    if not is_valid_path:
        return jsonify({
            "code": 400,
            "message": f"路径错误：{path_msg}",
            "result": {}
        }), 400
    abs_file_path = path_msg

    # 3. 读取并解析CSV（含列名清洗）
    csv_content, csv_msg = read_and_parse_csv(abs_file_path)
    if not csv_content:
        return jsonify({
            "code": 400,
            "message": f"CSV解析错误：{csv_msg}",
            "result": {}
        }), 400

    # 4. 调用模型分析
    result = call_qwen_model(api_key, csv_content)

    # 5. 返回结果
    return jsonify({
        "code": 200,
        "message": "分析成功",
        "data": result
    }), 200




# 七、问题和改进   路径参数
from modules.bsd.problem_improvement import ProblemImprovement
from modules.bsd.calculate_weight import AHPWeightCalculator  # 计算权重
@app.route('/api/problem_improvement')
def problem_improvement():
    """
    :return:
    {
        "改进建议": "(一)提升学生自主探究能力\n\t针对小组活动汇报展示占比低的问题，建议在小组活动后增设结构化展示环节：设计\"3-2-1汇报模板\"(3个发现-2个证据-1个疑问)，要求每组用思维导图呈现讨论成果，教师随机抽选2组使用实物展台投影讲解，其余组通过课堂应答器进行星级评价。每周评选\"最佳探究团队\"，将优秀作品汇编成电子期刊供全班学习。\n\n\t(二)强化高阶思维培养\n\t为弥补创造迁移活动缺失，可设计\"概念变形\"任务链：在知识理解基础上，布置\"改编例题条件\"活动(如修改概率题中的约束参数)，要求学生编写2道变式题并交换解答；后续开展\"生活概率学家\"项目，让学生用手机拍摄超市促销、天气预报等生活场景，用课堂知识分析其中的概率问题，制作1分钟解说视频上传班级学习平台。\n\n\t(三)优化师生互动模式\n\t改善教师单向讲解倾向，可采用\"思考-配对-分享\"的改良策略：教师讲解后抛出开放性问题，先给予90秒独立思考时间(要求用便签纸记录)，再组织相邻学生进行2分钟观点交换，最后教师选择3组不同层次的学生分享，用双色白板分类呈现\"正确思路\"和\"典型误区\"，并对后者开展针对性辨析。\n\n\t(四)改善课堂情感体验\n\t降低消极情绪占比，建议实施\"情感温度计\"机制：在教室设置红黄绿三色情绪牌，课中穿插3次30秒的情绪自评；针对消极情绪学生，设计\"专家助手\"角色(如器材管理员、计时员等)，通过责任赋予提升参与感。课后采用匿名情绪便签收集反馈，每周据此调整1-2个教学活动的难度梯度。",
        "问题分析": "数据表明，本节课各项指标表现整体接近优质课水平，但在学生参与度和高阶思维培养方面仍有一定的改进空间。例如，小组活动环节虽组织有序，但学生深度互动不足，该环节汇报展示占比低于优质课，更多停留在任务执行层面，未能充分激发学生批判性思维和创造性表达。在认知层次层面，虽然知识理解类活动占比较高，但表达交流和创造迁移类活动明显不足，特别是创造迁移类活动完全缺失，反映出对学生高阶思维能力的培养有待加强。师生互动层面主要是问答式对话，提问类话语占比高于优质课而陈述类话语显著偏少，表现为教师主导性过强，缺乏对学生观点系统性阐述的机会，限制了学生语言表达和逻辑思维的发展。此外，学生情感状态中消极情绪占比是优质课的两倍，中性情绪也较高，说明课堂氛围和激励机制需要进一步优化以提升学生参与积极性。"
    }
    """
    API_KEY = api_key1  # 请替换为你的实际API密钥

    # 接收CSV文件路径参数
    teacher_behavior_csv = request.args.get('teacher_behavior_csv')
    discourse_form_csv = request.args.get('discourse_form_csv')
    discourse_function_csv = request.args.get('discourse_function_csv')
    teacher_emotion_csv = request.args.get('teacher_emotion_csv')

    # 检查必要参数
    if not all([teacher_behavior_csv, discourse_form_csv, discourse_function_csv, teacher_emotion_csv]):
        return jsonify({"error": "缺少必要的CSV文件路径参数"}), 400

    csv_files = {
        '师生行为': teacher_behavior_csv,
        '话语形式': discourse_form_csv,
        '话语功能': discourse_function_csv,
        '师生情绪': teacher_emotion_csv
    }

    # 计算权重
    data_file = r".\modules\bsd\test\ap_test\ap_test_1.json"
    calculator = AHPWeightCalculator(file_path=data_file)
    # 加载数据
    experts_data = calculator.load_data()
    # 处理所有专家数据
    results = calculator.process_all_experts(experts_data)
    # 保存结果
    output_file = calculator.save_results(results)
    print(output_file)

    # weight_file_path = r'.\modules\bsd\result\weight\local_weight_vectors_20250801_115218.json'
    weight_file_path = output_file

    # 创建总结器实例
    problem_improvement = ProblemImprovement(api_key=API_KEY, csv_files=csv_files, weight_file_path=weight_file_path)

    try:
        # 处理口水稿文件
        problem_analysis = problem_improvement.get_problem_analysis()["problem_analysis"]
        improvement_suggestions = problem_improvement.get_improvement_suggestions()["improvement_suggestions"]
        print("问题分析：", problem_analysis)
        print("改进建议：", improvement_suggestions)
        results = {"问题分析":problem_analysis,"改进建议":improvement_suggestions}
        return jsonify(results)
    except Exception as e:
        print(f"处理失败: {str(e)}")




# CV
# 读取JSON文件 视频文件
def read_json_file(file_path):
    try:
        with open(file_path, 'r', encoding='utf-8') as file:
            data = json.load(file)
            return data
    except FileNotFoundError:
        print(f"文件 {file_path} 未找到")
        return None
    except json.JSONDecodeError as e:
        print(f"JSON解析错误: {e}")
        return None

@app.route('/api/cv_behavior_emo')
def cv_behavior_emo():
    query_dict = {
        "videoUrl": r"C:\Users\Administrator\Desktop\test.mp4",
        "videoText": {
            "sentenceContent": "下课",
            "beginTime": 5,
            "endTime": 6,
            "role": "1",
            "roleName": "老师"
        },
        "videoID": "a4adeb78808b4381b569d96bd2c72c09",
        "aiCodes": [
            {"aiCode": "TEACHER_ACTION", "frameInterval": 1},
            {"aiCode": "TEACHER_ATTENTION", "frameInterval": 1},
            {"aiCode": "TEACHER_TRAJ", "frameInterval": 1},
            {"aiCode": "STU_EXPRESSION", "frameInterval": 1},
        ]
    }

    video_path = request.args.get('video_path')
    audio_text_file_path = request.args.get('cv_speak_path')


    # 替换为你的音频 JSON 文件路径
    # audio_text_file_path = r'D:\pycharm\project_bsd\pythonProject4\csv_CV_result\20250825130432_result_cv.json'
    audio_text_data = read_json_file(audio_text_file_path)
    print(f"读取 JSON 结果: {audio_text_data is not None}")  # 检查是否读取成功
    if audio_text_data:
        query_dict['videoText'] = audio_text_data['videoText']
        # query_dict['videoUrl'] = r'C:\Users\Administrator\Desktop\test.mp4'
        query_dict['videoUrl'] = video_path

    # ---------------------------
    # 通过 HTTP POST 调用 FastAPI 服务
    # ---------------------------
    url = "http://192.168.3.6:8090/analyze"  # 服务地址
    response = requests.post(url, json=query_dict)

    if response.status_code == 200:
        result = response.json()
        print("调用成功:", json.dumps(result, ensure_ascii=False, indent=2))
        print(result)
        with open("./CV结果/1.json",'w',encoding='utf8') as f:
            f.write(json.dumps(result['result'], ensure_ascii=False, indent=2))
        return jsonify({"result": result,"cv_path":"./CV结果/1.json"})
    else:
        print("调用失败:", response.status_code, response.text)
        return jsonify({"response.status_code":response.status_code,"response.text":response.text})





# 四、师生行为分析
# 六、师生情绪分析
import json
import os
import shutil
from flask import jsonify, request, send_from_directory
import requests

from modules.tea_stu_behavior import behavior_analyze

# 目标目录（可配置）
OUTPUT_DIR = './师生情绪与行为'
@app.route('/api/teach_stu_behavior')
def call_module4():
    # 确保目标目录存在
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # 1. 获取前端传递的videoId
    video_id = request.args.get('video_id')
    if not video_id:
        return jsonify({"error": "缺少视频ID参数：video_id"}), 400

    cv_path = request.args.get('cv_path')

    # with open(r'.\modules\tea_stu_behavior\input\cv_result.json', 'r', encoding='utf-8') as file:
    with open(cv_path, 'r', encoding='utf-8') as file:
        cv_obj = json.load(file)


    # 2. 构建CSV文件路径（与video_to_txt接口保持一致）
    csv_filename = f"{video_id}_result.csv"
    csv_path = os.path.join(app.config['CSV_FOLDER'], csv_filename)

    if os.path.exists(csv_path):
        print(f"CSV文件已存在（videoId：{video_id}），直接使用缓存：{csv_path}")
        input_file = csv_path
    else:
        print(f"CSV文件不存在（videoId：{video_id}），调用接口生成")
        videos_response = requests.get(
            "http://127.0.0.1:5000/api/video_to_txt",
            params={"video_id": video_id}
        )
        try:
            videos_response.raise_for_status()
        except requests.exceptions.HTTPError as e:
            return jsonify({"error": f"调用视频转文本接口失败：{str(e)}"}), 500

        txt_csv_path = videos_response.json()
        if not txt_csv_path or 'output_file' not in txt_csv_path:
            return jsonify({"error": "视频转文本接口返回格式错误"}), 500

        input_file = txt_csv_path['output_file']

    # 调用行为分析模块
    result = behavior_analyze(api_key=api_key1,
                              class_audio_csv=input_file,
                              cv_obj_json=cv_obj)
    result_dict = json.loads(result)

    # === 处理两个CSV文件：重命名并移动到目标目录 ===
    updated_result = result_dict.copy()  # 保留原始结果

    ls = []
    for key in ['teach_student_emotions', 'teach_student_behavior']:
        if key in result_dict and result_dict[key]:
            src_path = result_dict[key]
            if not os.path.exists(src_path):
                print(f"警告：文件不存在，跳过处理 {key}: {src_path}")
                continue

            # 提取原文件名
            filename = os.path.basename(src_path)
            # 添加 video_id 前缀
            new_filename = f"{video_id}_{filename}"
            dst_path = os.path.join(OUTPUT_DIR, new_filename)

            # 复制文件（保留原文件）
            shutil.copy2(src_path, dst_path)
            print(f"已复制并重命名文件: {src_path} -> {dst_path}")

            # 更新返回的路径为新路径
            updated_result[key] = dst_path
            ls.append(dst_path)
    print("@@@@@@@@@@@@@@@@@@@@@@",ls[0])
    print(ls[1])
    # 返回更新后的结果
    return jsonify({
        "code": 200,
        "message": "成功",
        "data": updated_result,
        "teach_student_emotions":ls[0],
        "teach_student_behavior":ls[1]
    })



""" 多接口调用（串行 测试用 不用）"""
# curl -X POST "http://localhost:5000/api/upload-video" -F "video=@C:\Users\19947\Desktop\AI课堂教学评价系统相关材料\视频材料\test.mp4"  -F "courseName=高等数学"  -F "teacherName=张老师"  -F "teachingTime=2025-07-29 上午"  -F "uploadTime=2025-07-29 10:15:23"  -F "courseScore=5"  -F "courseType=必修"  -F "school=XX大学"  -F "grade=大一"  -F "teachingBuilding=主教楼"  -F "class=计算机1班"  -F "classroom=101"  -F "operation=正常授课"
@app.route('/api/zhenghe', methods=['POST'])
def zhenghe():
    current_time = datetime.now()
    time_str1 = current_time.strftime("%Y-%m-%d %H:%M:%S")

    # 检查是否有视频文件
    if 'video' not in request.files:
        return jsonify({'error': '未上传视频文件'}), 400
    video_file = request.files['video']

    # 检查文件格式
    if not (video_file and allowed_file(video_file.filename)):
        return jsonify({'error': '不支持的文件格式，仅允许：mp4, mov, webm, avi'}), 400

    # 生成唯一文件名（避免重复）
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')


    # 获取视频信息（表单数据）
    video_info = {
        'courseName': request.form.get('courseName'),
        'teacherName': request.form.get('teacherName'),
        'teachingTime': request.form.get('teachingTime'),
        'uploadTime': request.form.get('uploadTime'),
        'courseScore': request.form.get('courseScore'),
        'courseType': request.form.get('courseType'),
        'school': request.form.get('school'),
        'grade': request.form.get('grade'),
        'teachingBuilding': request.form.get('teachingBuilding'),
        'class': request.form.get('class'),
        'classroom': request.form.get('classroom'),
        'operation': request.form.get('operation'),
        # 新增：保存视频文件名（关键！用于后续定位视频文件）
        'filename': f"{timestamp}_{video_file.filename}"
    }

    filename = video_info['filename']  # 直接使用上面定义的文件名
    video_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)


    # 保存视频文件
    video_file.save(video_path)

    # 生成封面图
    thumbnail_filename = f"{timestamp}_thumbnail.jpg"
    thumbnail_path = os.path.join(app.config['THUMBNAIL_FOLDER'], thumbnail_filename)
    generate_thumbnail(video_path, thumbnail_path)

    # 保存视频信息（包含文件名，用于后续关联）
    info_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{timestamp}_info.json")
    with open(info_path, 'w', encoding='utf-8') as f:
        json.dump(video_info, f, ensure_ascii=False, indent=2)

    video_id = timestamp  #####################


    # 将CSV文件内容传递到前端
    # 师生话语对话内容
    videos_response = requests.get(
        "http://localhost:5000/api/csv-data",
        params={  # 在这里传递参数
            "video_id": video_id,
        }
    )
    videos_response.raise_for_status()
    speak = videos_response.json()["data"]


    # 二、教学内容
    # 课堂内容总结
    current_time = datetime.now()
    time_str2 = current_time.strftime("%Y-%m-%d %H:%M:%S")

    videos_response = requests.get(
        "http://localhost:5000/api/content_sumary",
        params={  # 在这里传递参数
            "video_id": video_id,
        }
    )
    videos_response.raise_for_status()
    summary = videos_response.json()
    print("summary#############",summary)
    current_time = datetime.now()
    time_str3 = current_time.strftime("%Y-%m-%d %H:%M:%S")

    # 计算教学评分
    videos_response = requests.get(
        "http://localhost:5000/api/calculate_score",
        # params={  # 在这里传递参数
        #     "video_id": video_id,
        # }
    )
    videos_response.raise_for_status()
    rating = videos_response.json()
    current_time = datetime.now()
    time_str4 = current_time.strftime("%Y-%m-%d %H:%M:%S")

    # 三、综合评价
    videos_response = requests.get(
        "http://localhost:5000/api/comprehensive_assessment",
        params={  # 在这里传递参数
            "video_id": video_id,
        }
    )
    videos_response.raise_for_status()
    review = videos_response.json()
    print("review##################",review)
    current_time = datetime.now()
    time_str5 = current_time.strftime("%Y-%m-%d %H:%M:%S")


    # 五、话语分析 全部
    videos_response = requests.get(
        "http://localhost:5000/api/discourse_analysis",
        params={  # 在这里传递参数
            "video_id": video_id,
        }
    )
    videos_response.raise_for_status()
    speak_analyze = videos_response.json()
    # result = {"话语形式分析结果":discourse_form_json,
    #           "话语功能分析结果":discourse_function_results["discourse_form"],
    #           "其他话语分析结果":other_discourse_result,
    #           "话语形式分析开始时间":time_str1,
    #           "话语形式分析结束时间":time_str2,
    #           "话语功能分析开始时间":time_str3,
    #           "话语功能分析结束时间":time_str4,
    #           "其他话语分析开始时间":time_str5,
    #           "其他话语分析结束时间":time_str6}


    # 七、问题改进
    videos_response = requests.get(
        "http://localhost:5000/api/problem_improvement",
        # params={  # 在这里传递参数
        #     "video_id": video_id,
        # }
    )
    videos_response.raise_for_status()
    improvement = videos_response.json()["改进建议"]
    improvement_analyze = videos_response.json()["问题分析"]



    return jsonify({
        'success': True,
        'videoId': timestamp,  # 用时间戳作为唯一ID
        'filename': filename,
        'thumbnailUrl': f'/api/thumbnails/{thumbnail_filename}',  # 封面访问路径
        'videoInfo': video_info,
        '上传时间': time_str1,
        '课堂内容总结开始时间': time_str2,
        '课堂内容总结结束时间': time_str3,
        '计算教学评分开始时间': time_str3,
        '计算教学评分结束时间': time_str4,
        '综合评价开始时间': time_str4,
        '综合评价结束时间': time_str5,

        '师生话语对话内容': speak,
        '课堂内容总结': summary,
        '教学评分': rating,
        '综合评价': review,
        '话语分析': speak_analyze,
        '改进建议': improvement,
        '问题分析': improvement_analyze
    })



""" 多接口调用 """

# 任务步骤映射：接口标识 → 中文名称（与你需要的任务名称对应）
TASK_STEPS = {
    "video_to_txt": "提取语音和文本",
    "cv_behavior_emo": "CV师生情绪行为",
    "discourse_analysis": "话语分析",
    "teach_stu_behavior": "师生情绪与师生行为",
    "content_sumary": "教学内容总结",
    "calculate_score": "教学评分",
    "comprehensive_assessment": "综合评价",
    "problem_improvement": "问题改进"
}

# 任务进度存储（线程安全）
# 格式：{video_id: {step_key: {"status": "排队中/分析中/分析完成/失败", "start_time": "...", "end_time": "..."}, ...}}
task_progress = {}
# 进度锁（确保多线程读写安全）
progress_lock = Lock()

TASK_PROGRESS_FILE = os.path.join(os.path.dirname(__file__), "整合结果", "data", "task-process.json")
def ensure_dir(path):
    """确保目录存在，不存在则创建"""
    if not os.path.exists(path):
        os.makedirs(path, exist_ok=True)
def save_task_progress():
    """将当前task_progress保存到JSON文件"""
    try:
        # 确保存储目录存在
        ensure_dir(os.path.dirname(TASK_PROGRESS_FILE))

        # 加锁保证数据一致性（防止写入时被其他线程修改）
        with progress_lock:
            # 深拷贝避免序列化时的线程冲突（可选，视数据量而定）
            data_to_save = json.dumps(task_progress, ensure_ascii=False, indent=2)

            # 写入文件
            with open(TASK_PROGRESS_FILE, "w", encoding="utf-8") as f:
                f.write(data_to_save)
        # print(f"✅ 任务进度已保存到 {TASK_PROGRESS_FILE}")  # 调试用

    except Exception as e:
        print(f"❌ 保存任务进度失败: {str(e)}")
def load_task_progress():
    """从JSON文件加载任务进度到task_progress"""
    global task_progress  # 声明操作全局变量
    try:
        if not os.path.exists(TASK_PROGRESS_FILE):
            print(f"⚠️ 任务进度文件不存在，将创建新文件: {TASK_PROGRESS_FILE}")
            return

        # 读取文件内容
        with open(TASK_PROGRESS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)

        # 加锁更新全局task_progress
        with progress_lock:
            task_progress = data  # 直接覆盖现有内存数据
        print(f"✅ 已从 {TASK_PROGRESS_FILE} 加载任务进度，共 {len(task_progress)} 个任务")

    except json.JSONDecodeError:
        print(f"❌ 任务进度文件损坏，将重新创建: {TASK_PROGRESS_FILE}")

    except Exception as e:
        print(f"❌ 加载任务进度失败: {str(e)}")



from datetime import datetime
# 后台处理线程函数
def init_task_progress(video_id):
    """初始化任务进度跟踪"""
    with progress_lock:
        task_progress[video_id] = {
            step_key: {
                "task_name": TASK_STEPS[step_key],
                "status": "排队中",
                "start_time": None,
                "end_time": None,
                "api_url": f"http://localhost:5000/api/{step_key}"
            } for step_key in TASK_STEPS
        }
    save_task_progress()  # 初始化后立即保存


def update_task_step(video_id, step_key, status, start_time=None, end_time=None):
    """更新任务步骤状态"""
    with progress_lock:
        if video_id in task_progress and step_key in task_progress[video_id]:
            task_progress[video_id][step_key]["status"] = status
            if start_time:
                task_progress[video_id][step_key]["start_time"] = start_time
            if end_time:
                task_progress[video_id][step_key]["end_time"] = end_time
    save_task_progress()  # 初始化后立即保存

def csv_to_complete_kv(csv_file_path, encoding=None):
    """CSV文件转字典工具函数"""
    if not csv_file_path or not os.path.exists(csv_file_path):
        return {"error": f"CSV文件不存在: {csv_file_path}"}

    def detect_encoding(file_path):
        with open(file_path, 'rb') as f:
            return chardet.detect(f.read(10240))['encoding'] or 'utf-8'

    def fix_encoding(s):
        if not s:
            return s
        for enc in ['utf-8', 'gbk', 'gb2312', 'utf-16']:
            try:
                return s.encode('latin-1').decode(enc)
            except UnicodeError:
                continue
        return ''.join([c for c in s if c.isprintable()])

    target_encoding = encoding or detect_encoding(csv_file_path)
    try:
        with open(csv_file_path, 'r', encoding=target_encoding, errors='replace') as f:
            reader = csv.reader(f)
            headers = [fix_encoding(h.strip()) for h in next(reader, [])]
            if not headers:
                return {"error": "CSV文件无表头数据"}

            result = {}
            for row_index, row in enumerate(reader):
                row_data = {}
                for i, header in enumerate(headers):
                    row_data[header] = row[i].strip() if i < len(row) else ''
                result[row_index] = row_data
            return result

    except UnicodeDecodeError:
        if not encoding:
            return csv_to_complete_kv(csv_file_path, encoding='gbk')
        return {"error": f"无法用{encoding}编码读取文件"}
    except Exception as e:
        return {"error": f"处理CSV失败: {str(e)}"}


import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import time


def requests_retry_session(
        retries=3,  # 重试3次
        backoff_factor=1,  # 重试间隔：1s, 2s, 4s...
        status_forcelist=(500, 502, 503, 504, 429),  # 需重试的状态码
        session=None,
        timeout=60  # 默认超时60s，可按需调整
    ):
    """创建带重试和超时的请求会话"""
    session = session or requests.Session()
    retry = Retry(
        total=retries,
        read=retries,
        connect=retries,
        backoff_factor=backoff_factor,
        status_forcelist=status_forcelist,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount('http://', adapter)
    session.mount('https://', adapter)

    # 包装请求方法，添加全局超时
    original_request = session.request

    def wrapped_request(method, url, **kwargs):
        kwargs.setdefault('timeout', timeout)
        return original_request(method, url, **kwargs)

    session.request = wrapped_request
    return session


# 多线程
def process_queue():
    """完整的后台任务处理函数，带进度跟踪"""
    print("✅ 后台分析队列处理器已启动")

    while True:
        try:
            # 获取任务
            video_id = analysis_queue.get()
            if video_id is None:
                print("⚠️ 收到退出信号，队列处理器准备停止")
                analysis_queue.task_done()
                continue

            print(f"🔄 开始处理任务: {video_id}")
            init_task_progress(video_id)  # 初始化进度跟踪
            time_format = lambda: datetime.now().strftime('%Y-%m-%d %H:%M:%S')

            # 1. 加载视频信息
            info_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{video_id}_info.json")
            video_info = {}
            if os.path.exists(info_path):
                try:
                    with open(info_path, 'r', encoding='utf-8') as f:
                        video_info = json.load(f)
                    print(f"✅ 已加载视频信息: {video_id}")
                except Exception as e:
                    print(f"⚠️ 加载视频信息失败: {str(e)}")

            # 2. 恢复任务上下文
            task_restored = False
            with task_lock:
                if video_id not in tasks:
                    print(f"⚠️ 尝试从task_history恢复任务 {video_id}")

                    if video_id not in task_history:
                        print(f"❌ 任务 {video_id} 不存在于task_history")
                        analysis_queue.task_done()
                        continue

                    record = task_history[video_id]
                    filename = record['filename']
                    original_filename = filename.split('_', 1)[1] if '_' in filename else filename

                    tasks[video_id] = {
                        'video_id': video_id,
                        'filename': filename,
                        'original_filename': original_filename,
                        'upload_time': record.get('uploadTime', datetime.now().isoformat()),
                        'status': '正在分析',
                        'video_info': video_info,
                        'thumbnail_url': f'/api/thumbnails/{video_id}_thumbnail.jpg',
                        'result': None,
                        'start_time': time_format()
                    }
                    task_restored = True
                    print(f"✅ 已恢复任务 {video_id}")

            if video_id not in tasks:
                print(f"❌ 任务 {video_id} 无法恢复，跳过")
                analysis_queue.task_done()
                continue

            # 更新任务状态
            with task_lock:
                if not task_restored:
                    tasks[video_id]['status'] = '正在分析'
                    tasks[video_id]['start_time'] = time_format()
                if video_id in task_history:
                    task_history[video_id]['status'] = 'processing'
                    task_history[video_id]['startedAt'] = datetime.now().isoformat()
                    save_task_history()

            # 3. 初始化结果
            result = {
                "video_basic_info": video_info,
                "CV_rating": {"师生行为": None, "师生情绪": None},
                "teach_stu_speak_content": [],
                "CV_Recognise_content": [],
                "speaking_analyze": {"analysis": ""},
                "teach_stu_emo_behavior": {"error": ""},
                "teaching_content_summary": {"summary": "", "key_points": []},
                "teaching_rating": {"total_score": 0, "criteria": {}},
                "comprehensive_review": {"evaluation": ""},
                "improvement_opinion": "",
                "question_analyze": ""
            }

            # 4. 接口调用（带进度跟踪）
            cv_speak_path = None
            video_path = None
            cv_path = None
            speak_csv_path = None
            teach_stu_emo = None
            teach_stu_beha = None


            timeout = 6000 # 秒
            # 4.1 提取语音和文本
            print("@@@======提取语音和文本======")
            step_key = "video_to_txt"
            update_task_step(video_id, step_key, "分析中", start_time=time_format())
            try:
                session = requests_retry_session(timeout=timeout)
                resp = session.get("http://localhost:5000/api/video_to_txt", params={"video_id": video_id})
                resp.raise_for_status()  # 非 200 状态码抛出异常

                # resp = requests.get("http://localhost:5000/api/video_to_txt", params={"video_id": video_id})
                # resp.raise_for_status()
                cv_speak_path = resp.json()["cv_speak_path"]
                video_path = resp.json()["video_path"]

                update_task_step(video_id, step_key, "分析完成", end_time=time_format())
            except Exception as e:
                err_msg = f"❌ {TASK_STEPS[step_key]}失败: {str(e)}"
                print(err_msg)
                update_task_step(video_id, step_key, f"失败: {str(e)[:20]}", end_time=time_format())


            print("@@@======五个时间段提取======")
            try:
                session = requests_retry_session(timeout=timeout)
                resp = session.get("http://localhost:5000/api/analyze-teaching-segments", params={"video_id": video_id})
                resp.raise_for_status()  # 非 200 状态码抛出异常
                result['analyze-teaching-segments'] = resp.json()
            except Exception as e:
                print(f"话语内容失败 {video_id}: {e}")
                result['teach_stu_speak_content'] = []


            # 4.2 话语内容
            print("@@@======话语内容======")
            try:
                session = requests_retry_session(timeout=timeout)
                resp = session.get("http://localhost:5000/api/csv-data", params={"video_id": video_id})
                resp.raise_for_status()  # 非 200 状态码抛出异常

                # resp = requests.get("http://localhost:5000/api/csv-data", params={"video_id": video_id})
                # resp.raise_for_status()
                result['teach_stu_speak_content'] = resp.json().get("data", [])
            except Exception as e:
                print(f"话语内容失败 {video_id}: {e}")
                result['teach_stu_speak_content'] = []

            # 4.3 CV师生情绪行为
            print("@@@======CV师生情绪行为======")
            step_key = "cv_behavior_emo"
            update_task_step(video_id, step_key, "分析中", start_time=time_format())
            try:
                session = requests_retry_session(timeout=timeout)

                resp = session.get(
                    "http://localhost:5000/api/cv_behavior_emo",
                    params={"video_path": video_path, "cv_speak_path": cv_speak_path}
                )
                resp.raise_for_status()
                cv_path = resp.json()["cv_path"]
                result['CV_Recognise_content'] = resp.json()['result']
                update_task_step(video_id, step_key, "分析完成", end_time=time_format())
            except Exception as e:
                err_msg = f"❌ {TASK_STEPS[step_key]}失败: {str(e)}"
                print(err_msg)
                update_task_step(video_id, step_key, f"失败: {str(e)[:20]}", end_time=time_format())

            # 4.4 话语分析
            print("@@@======话语分析======")
            step_key = "discourse_analysis"
            update_task_step(video_id, step_key, "分析中", start_time=time_format())
            try:
                session = requests_retry_session(timeout=timeout)

                resp = session.get("http://localhost:5000/api/discourse_analysis", params={"video_id": video_id})
                resp.raise_for_status()
                speak_csv_path = resp.json()['csv_data']
                result['speaking_analyze'] = resp.json()
                update_task_step(video_id, step_key, "分析完成", end_time=time_format())
            except Exception as e:
                err_msg = f"❌ {TASK_STEPS[step_key]}失败: {str(e)}"
                print(err_msg)
                update_task_step(video_id, step_key, f"失败: {str(e)[:20]}", end_time=time_format())

            # 4.5 师生情绪与行为
            print("@@@======师生情绪与行为======")
            step_key = "teach_stu_behavior"
            update_task_step(video_id, step_key, "分析中", start_time=time_format())
            try:
                session = requests_retry_session(timeout=timeout)

                resp = session.get(
                    "http://localhost:5000/api/teach_stu_behavior",
                    params={"video_id": video_id, "cv_path": cv_path}
                )
                resp.raise_for_status()
                teach_stu_emo = resp.json()["teach_student_emotions"]
                teach_stu_beha = resp.json()["teach_student_behavior"]
                result['teach_stu_emo_behavior'] = resp.json()
                update_task_step(video_id, step_key, "分析完成", end_time=time_format())
            except Exception as e:
                err_msg = f"❌ {TASK_STEPS[step_key]}失败: {str(e)}"
                print(err_msg)
                update_task_step(video_id, step_key, f"失败: {str(e)[:20]}", end_time=time_format())

            # 4.6 教学内容总结
            print("@@@======教学内容总结======")
            step_key = "content_sumary"
            update_task_step(video_id, step_key, "分析中", start_time=time_format())
            try:
                session = requests_retry_session(timeout=timeout)

                resp = session.get("http://localhost:5000/api/content_sumary", params={"video_id": video_id})
                resp.raise_for_status()
                result['teaching_content_summary'] = resp.json()
                update_task_step(video_id, step_key, "分析完成", end_time=time_format())
            except Exception as e:
                err_msg = f"❌ {TASK_STEPS[step_key]}失败: {str(e)}"
                print(err_msg)
                update_task_step(video_id, step_key, f"失败: {str(e)[:20]}", end_time=time_format())

            # 4.7 教学评分
            print("@@@======教学评分======")
            step_key = "calculate_score"
            update_task_step(video_id, step_key, "分析中", start_time=time_format())
            try:
                discourse_form_csv = speak_csv_path["话语形式csv"] if (
                            speak_csv_path and isinstance(speak_csv_path, dict)) else ""
                discourse_function_csv = speak_csv_path["话语功能csv"] if (
                            speak_csv_path and isinstance(speak_csv_path, dict)) else ""

                csv_params = {
                    "teacher_behavior_csv": teach_stu_beha,
                    "discourse_form_csv": discourse_form_csv,
                    "discourse_function_csv": discourse_function_csv,
                    "teacher_emotion_csv": teach_stu_emo
                }

                session = requests_retry_session(timeout=timeout)

                resp = session.get("http://localhost:5000/api/calculate_score", params=csv_params)
                resp.raise_for_status()
                result['teaching_rating'] = resp.json()
                update_task_step(video_id, step_key, "分析完成", end_time=time_format())
            except Exception as e:
                err_msg = f"❌ {TASK_STEPS[step_key]}失败: {str(e)}"
                print(err_msg)
                update_task_step(video_id, step_key, f"失败: {str(e)[:20]}", end_time=time_format())

            # 4.8 综合评价
            step_key = "comprehensive_assessment"
            update_task_step(video_id, step_key, "分析中", start_time=time_format())
            try:
                # teacher_behavior_csv = r".\modules\bsd\doc\师生行为.csv"
                # discourse_form_csv = r".\modules\bsd\doc\话语形式.csv"
                # discourse_function_csv = r".\modules\bsd\doc\话语功能.csv"
                # teacher_emotion_csv = r".\modules\bsd\doc\师生情绪.csv"


                session = requests_retry_session(timeout=timeout)
                resp = session.get(
                    "http://localhost:5000/api/comprehensive_assessment",
                    params={
                        "video_id": video_id,
                        "teacher_behavior_csv": teach_stu_beha,
                        "discourse_form_csv": discourse_form_csv,
                        "discourse_function_csv": discourse_function_csv,
                        "teacher_emotion_csv": teach_stu_emo
                    }
                )
                resp.raise_for_status()
                result['comprehensive_review'] = resp.json()
                update_task_step(video_id, step_key, "分析完成", end_time=time_format())
            except Exception as e:
                err_msg = f"❌ {TASK_STEPS[step_key]}失败: {str(e)}"
                print(err_msg)
                update_task_step(video_id, step_key, f"失败: {str(e)[:20]}", end_time=time_format())

            # 4.9 CV评分数据整理
            print("@@@@@@评分数据写入中")
            try:
                if teach_stu_beha and os.path.exists(teach_stu_beha):
                    result['CV_rating']['师生行为'] = csv_to_complete_kv(teach_stu_beha)
                else:
                    result['CV_rating']['师生行为'] = {"error": f"师生行为CSV路径无效: {teach_stu_beha}"}

                if teach_stu_emo and os.path.exists(teach_stu_emo):
                    result['CV_rating']['师生情绪'] = csv_to_complete_kv(teach_stu_emo)
                else:
                    result['CV_rating']['师生情绪'] = {"error": f"师生情绪CSV路径无效: {teach_stu_emo}"}
            except Exception as e:
                print(f"❌ CV评分数据整理失败: {str(e)}")

            # 4.10 问题改进
            step_key = "problem_improvement"
            update_task_step(video_id, step_key, "分析中", start_time=time_format())
            try:
                csv_params = {
                    "teacher_behavior_csv": teach_stu_beha,
                    "discourse_form_csv": discourse_form_csv,
                    "discourse_function_csv": discourse_function_csv,
                    "teacher_emotion_csv": teach_stu_emo
                }

                session = requests_retry_session(timeout=timeout)
                resp = session.get("http://localhost:5000/api/problem_improvement", params=csv_params)
                resp.raise_for_status()
                data = resp.json()
                result['improvement_opinion'] = data.get("改进建议", "")
                result['question_analyze'] = data.get("问题分析", "")
                update_task_step(video_id, step_key, "分析完成", end_time=time_format())
            except Exception as e:
                err_msg = f"❌ {TASK_STEPS[step_key]}失败: {str(e)}"
                print(err_msg)
                update_task_step(video_id, step_key, f"失败: {str(e)[:20]}", end_time=time_format())

            # 5. 保存结果
            try:
                result_path = os.path.join(app.config['zhenghe'], f"{video_id}_result.json")
                os.makedirs(app.config['zhenghe'], exist_ok=True)
                with open(result_path, 'w', encoding='utf-8') as f:
                    json.dump(result, f, ensure_ascii=False, indent=2)
                print(f"✅ 分析结果已保存: {result_path}")
            except Exception as e:
                print(f"❌ 保存结果文件失败: {str(e)}")

            # 6. 更新任务状态为完成
            with task_lock:
                tasks[video_id]['status'] = '已完成'
                tasks[video_id]['result'] = result
                tasks[video_id]['completed_time'] = time_format()
                if video_id in task_history:
                    task_history[video_id]['status'] = 'completed'
                    task_history[video_id]['completedAt'] = datetime.now().isoformat()
                    save_task_history()

            print(f"✅ 任务 {video_id} 分析完成")

        except Exception as e:
            print(f"🔥 处理任务时发生严重错误 {video_id}: {str(e)}")
            try:
                with task_lock:
                    if 'video_id' in locals() and video_id in tasks:
                        tasks[video_id]['status'] = f'分析失败: {str(e)[:50]}...'
                    if 'video_id' in locals() and video_id in task_history:
                        task_history[video_id]['status'] = 'failed'
                        task_history[video_id]['error'] = str(e)
                        task_history[video_id]['failedAt'] = datetime.now().isoformat()
                        save_task_history()
                if 'video_id' in locals():
                    for step_key in TASK_STEPS:
                        if task_progress.get(video_id, {}).get(step_key, {}).get("status") == "分析中":
                            update_task_step(video_id, step_key, f"失败: {str(e)[:20]}", end_time=time_format())
            except Exception as inner_e:
                print(f"❌ 更新失败状态时出错: {str(inner_e)}")

        finally:
            try:
                analysis_queue.task_done()
            except Exception as e:
                print(f"⚠️ task_done() 出错: {str(e)}")


def recover_broken_tasks():
    print("🔧 正在恢复中断的任务状态...")

    broken_count = 0
    now_iso = datetime.now().isoformat()

    with task_lock:
        for video_id, record in list(task_history.items()):  # 使用 list 避免迭代中修改问题
            status = record.get('status')
            if status in ['queued', 'processing']:
                print(f"🔍 发现未完成任务: {video_id}, status={status}")

                # ✅ 直接修改 task_history 中的 record
                task_history[video_id]['status'] = 'failed'
                task_history[video_id]['error'] = '程序意外终止，任务未完成'
                task_history[video_id]['recoveredAt'] = now_iso
                task_history[video_id]['failure_reason'] = 'crash_recovery'

                print(f"✅ 已将任务 {video_id} 的 status 从 '{status}' 改为 'failed'")
                broken_count += 1

        # ✅ 确保调用保存
        save_task_history()  # 这一步必须有！

    print(f"✅ 恢复完成，共 {broken_count} 个任务被标记为 failed")
    return broken_count


# 启动前加载历史进度
load_task_progress()
# 启动后台线程
threading.Thread(target=process_queue, daemon=True).start()



# 任务流管理
@app.route('/api/task-progress', methods=['GET'])
@require_role(["super_admin", "admin", "user"])  # 仅新增：拦截未登录用户
def get_task_progress(current_username, current_role):
    """
    实时获取任务流信息接口
    请求参数：video_id（视频ID，必填）
    返回：该任务的所有步骤状态、时间等信息
    """
    # 1. 获取并验证参数
    video_id = request.args.get('video_id', '').strip()
    if not video_id:
        return jsonify({
            "code": 400,
            "message": "参数错误",
            "error": "缺少必填参数video_id"
        }), 400

    # ---------------------- 仅新增：权限校验 ----------------------
    # 加载任务历史，确认视频的上传者（用于普通用户权限判断）
    def load_task_history():
        TASK_HISTORY_FILE = "./整合/data/task_history.json"  # 替换为你的实际任务历史文件路径
        try:
            with open(TASK_HISTORY_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    task_history_dict = load_task_history()
    # 同时检查持久化任务历史和内存任务（确保覆盖所有场景）
    task_info = task_history_dict.get(video_id) or task_history.get(video_id)

    # 普通用户仅能查看自己上传的任务进度
    if current_role == "user" and task_info:
        task_uploader = task_info.get("uploader")
        if task_uploader != current_username:
            return jsonify({
                "code": 403,
                "message": "权限不足",
                "error": "仅任务上传者或管理员可查看任务进度"
            }), 403
    # -------------------------------------------------------------------


    # 2. 读取任务进度（线程安全）
    with progress_lock:
        if video_id not in task_progress:
            return jsonify({
                "code": 404,
                "message": "任务不存在",
                "error": f"未找到video_id为{video_id}的任务或任务未开始"
            }), 404

        # 3. 整理进度数据（按执行顺序排序）
        steps_order = [
            "video_to_txt", "cv_behavior_emo", "discourse_analysis",
            "teach_stu_behavior", "content_sumary", "calculate_score",
            "comprehensive_assessment", "problem_improvement"
        ]
        progress_list = [task_progress[video_id][step_key] for step_key in steps_order]

        # 4. 计算整体状态
        overall_status = "排队中"
        if any(step["status"] == "分析中" for step in progress_list):
            overall_status = "分析中"
        elif all(step["status"] in ["分析完成", "失败"] for step in progress_list):
            overall_status = "已完成" if all(step["status"] == "分析完成" for step in progress_list) else "部分失败"

        # 5. 返回结果
        return jsonify({
            "code": 200,
            "message": "success",
            "data": {
                "video_id": video_id,
                "overall_status": overall_status,  # 任务整体状态
                "total_steps": len(progress_list),
                "completed_steps": sum(1 for step in progress_list if step["status"] == "分析完成"),
                "steps": progress_list  # 各步骤详细信息
            }
        })




# 编辑报告
DATA_DIR = "./整合结果"
os.makedirs(DATA_DIR, exist_ok=True)

# 定义允许更新的键路径配置
ALLOWED_KEY_PATHS = {
    # 顶级键
    "improvement_opinion": [],
    "question_analyze": [],
    "video_basic_info": [
        "courseName", "school", "educationStage", "grade",
        "teachingAge", "title", "teachingTime", "teacherName",
        "region", "courseType", "className", "teacherAge",
        "teacherTitle", "courseScore", "filename", "originalFilename",
        "videoId", "uploadTim", "uploadTimestamp"
    ],
    # 嵌套键
    "comprehensive_review": ["response"],
    "teaching_content_summary": ["response"],
    "teach_stu_emo_behavior": {
        "data": ["behavior_conclusion", "emotion_conclusion"]
    },
    "speaking_analyze": {
        "result": {
            "话语形式分析结果": {
                "discourse_form": ["summary"]
            },
            "话语功能分析结果": {
                "discourse_form": ["summary"]
            },
            "其他话语分析结果": ["conclusion"]
        }
    }
}

def get_file_path(video_id):
    """根据video_id生成文件路径"""
    # 文件名格式：video_id_result.json
    filename = f"{video_id}_result.json"
    return os.path.join(DATA_DIR, filename)
def is_valid_value(value):
    """判断值是否为有效非空值"""
    if value is None:
        return False
    if isinstance(value, str) and not value.strip():
        return False
    if isinstance(value, (dict, list)) and not value:
        return False
    return True
def update_nested_data(data, path_parts, value):
    """递归更新嵌套数据，仅处理有效值"""
    # 只更新有效非空值
    if not is_valid_value(value):
        return False

    if len(path_parts) == 1:
        data[path_parts[0]] = value
        return True

    current_key = path_parts[0]
    remaining_path = path_parts[1:]

    if current_key in data and isinstance(data[current_key], dict):
        return update_nested_data(data[current_key], remaining_path, value)
    return False
def process_updates(data, updates, parent_keys=None):
    """处理更新数据，仅更新允许的键和有效值"""
    if parent_keys is None:
        parent_keys = []
    updated = False  # 标记是否有实际更新

    if isinstance(updates, dict):
        for key, value in updates.items():
            current_path = parent_keys + [key]
            current_key = current_path[0]

            # 检查是否为允许更新的顶级键
            if current_key not in ALLOWED_KEY_PATHS:
                continue

            # 跳过无效值
            if not is_valid_value(value):
                continue

            # 处理不同层级的更新
            if len(current_path) == 1:
                # 顶级键处理
                if isinstance(ALLOWED_KEY_PATHS[current_key], dict):
                    # 递归处理嵌套结构
                    if key in data and isinstance(data[key], dict):
                        nested_updated = process_updates(data[key], value, current_path)
                        updated = updated or nested_updated
                else:
                    # 直接更新值（适用于非嵌套的顶级键）
                    data[key] = value
                    updated = True

            else:
                # 嵌套键处理
                nested_updated = update_nested_data(data, current_path, value)
                updated = updated or nested_updated

    return updated
@app.route('/api/edit-json', methods=['POST'])
def edit_json():
    try:
        # 获取请求参数
        video_id = request.json.get('video_id')
        updates = request.json.get('updates', {})

        if not video_id:
            return jsonify({"status": "error", "message": "请提供video_id参数"}), 400

        # 生成文件路径
        file_path = get_file_path(video_id)

        # 检查文件是否存在
        if not os.path.exists(file_path):
            return jsonify({
                "status": "error",
                "message": f"文件不存在，路径：{file_path}",
                "suggestion": f"请确认该video_id对应的文件已生成，文件名应为：{os.path.basename(file_path)}"
            }), 404

        # 读取JSON文件
        with open(file_path, 'r', encoding='utf-8') as f:
            try:
                json_data = json.load(f)
            except json.JSONDecodeError:
                return jsonify({"status": "error", "message": "JSON文件格式错误"}), 400

        # 深拷贝原始数据用于比较
        original_data = json.dumps(json_data, ensure_ascii=False, indent=2)

        # 处理更新（仅更新允许的键和有效值）
        has_updated = process_updates(json_data, updates)

        # 只有当有实际更新时才写入文件
        if has_updated:
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(json_data, f, ensure_ascii=False, indent=2)
            message = "JSON文件更新成功"
        else:
            message = "未检测到有效更新，文件未修改"

        return jsonify({
            "status": "success",
            "message": message,
            "has_updated": has_updated,
            "file_path": file_path
        })

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"操作失败: {str(e)}"
        }), 500



# 报告生成
"""  报告2  """
import json
import os
import matplotlib.pyplot as plt
import numpy as np
from docx import Document
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from wordcloud import WordCloud
import tempfile
import pdfkit
from matplotlib.patches import Wedge
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
import numpy as np
from datetime import datetime
from docx.shared import Inches
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle
from matplotlib.colors import LinearSegmentedColormap
import re
plt.switch_backend('Agg')  # 必须在创建图表(plt.subplots())之前执行

# Windows中文字体配置
plt.rcParams["font.family"] = ["SimHei", "Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False  # 正确显示负号
plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei"]

DEFAULT_ACTION_MAPPING = {
    8: {"name": "笔记记录", "color": "#1f77b4"},
    12: {"name": "小组讨论", "color": "#ff7f0e"},
    1: {"name": "举手回答", "color": "#2ca02c"},
    2: {"name": "提问互动", "color": "#d62728"},
    3: {"name": "专注听讲", "color": "#9467bd"},
    4: {"name": "翻阅资料", "color": "#8c564b"},
    5: {"name": "操作设备", "color": "#e377c2"},
    6: {"name": "短暂走神", "color": "#7f7f7f"},
    7: {"name": "记录重点", "color": "#bcbd22"},
    9: {"name": "练习解题", "color": "#17becf"}
}

def _format_seconds(sec):
    """将秒数格式化为 HH:MM:SS 字符串（便于横轴显示）"""
    hours = int(sec // 3600)
    minutes = int((sec % 3600) // 60)
    seconds = int(sec % 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

def clean_text(raw_text):
        # 移除Markdown标题符号（#及后面的空格）
        cleaned = re.sub(r'#{1,6}\s+', '', raw_text)
        # 移除分割线（---）
        cleaned = re.sub(r'---+', '', cleaned)
        # 移除加粗符号（**）
        cleaned = re.sub(r'\*\*', '', cleaned)
        # 移除括号内的百分比对比（如(4.92% vs. 12%)）
        cleaned = re.sub(r'\(\d+\.\d+% vs\. \d+%\)', '', cleaned)
        # 移除多余空行
        cleaned = re.sub(r'\n\s*\n', '\n', cleaned).strip()
        return cleaned

def generate_wordcloud(data, title, background_color='white'):
    """辅助函数：生成词云图（解决中文显示问题）"""
    # 处理空数据
    if not data:
        fig, ax = plt.subplots(figsize=(8, 6))
        ax.text(0.5, 0.5, "无数据", ha='center', va='center', fontsize=14)
        ax.axis('off')
        return fig

    # 查找系统中的中文字体（解决中文显示问题）
    def get_chinese_font():
        # 常见中文字体路径列表，根据系统自动适配
        font_candidates = [
            # Windows系统
            'C:/Windows/Fonts/simhei.ttf',  # 黑体
            'C:/Windows/Fonts/msyh.ttc',  # 微软雅黑
            'C:/Windows/Fonts/simsun.ttc',  # 宋体
            # Mac系统
            '/System/Library/Fonts/PingFang.ttc',  # 苹方
            '/Library/Fonts/Songti.ttc',  # 宋体
            # Linux系统
            '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
            '/usr/share/fonts/wqy-zenhei/wqy-zenhei.ttc'
        ]

        # 选择第一个存在的字体
        for font in font_candidates:
            if os.path.exists(font):
                return font
        return None  # 若未找到，使用默认字体（可能显示异常）

    # 生成词云
    wordcloud = WordCloud(
        font_path=get_chinese_font(),  # 关键：指定中文字体路径
        background_color=background_color,
        width=800,
        height=600,
        max_words=50,
        max_font_size=100,
        random_state=42
    ).generate_from_frequencies(data)

    # 创建图表
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.imshow(wordcloud, interpolation='bilinear')
    ax.set_title(title, fontsize=14, fontweight='bold', pad=20)
    ax.axis('off')
    plt.tight_layout(pad=0)

    return fig



@app.route('/api/report')
def report1():
    class ReportGenerator:
        def __init__(self, title="报告文档", output_dir="output"):
            self.document = Document()
            self.title = title
            self.output_dir = output_dir
            self.temp_images = []
            self.MAX_IMG_WIDTH = Inches(6.5)  # 后续图像约束用

            if not os.path.exists(output_dir):
                os.makedirs(output_dir)

            # 1. 正文样式：11pt + 1.2倍行间距
            normal_style = self.document.styles['Normal']
            normal_font = normal_style.font
            normal_font.name = 'SimHei'
            normal_font.size = Pt(11)  # 原10pt → 11pt
            normal_style.element.rPr.rFonts.set(qn('w:eastAsia'), 'SimHei')
            normal_style.paragraph_format.line_spacing = 1.2  # 行间距
            normal_style.paragraph_format.space_after = Pt(6)  # 段后留白

            # 2. 标题样式层级化
            heading_styles = {
                1: {'size': Pt(16), 'space_after': Pt(10)},  # 章节标题（第X章）
                2: {'size': Pt(14), 'space_after': Pt(8)},  # 小节标题（X.X）
                3: {'size': Pt(12), 'space_after': Pt(6)}  # 子小节标题
            }
            for level, style_info in heading_styles.items():
                heading_style = self.document.styles[f'Heading {level}']
                heading_font = heading_style.font
                heading_font.name = 'SimHei'
                heading_font.size = style_info['size']
                heading_font.bold = True
                heading_style.element.rPr.rFonts.set(qn('w:eastAsia'), 'SimHei')
                heading_style.paragraph_format.space_after = style_info['space_after']

            # 3. 文档大标题单独处理（add_title方法中用）
            self.title_font_size = Pt(20)

        def save_docx(self, filename=None):
            """保存为docx文件"""
            if not filename:
                filename = f"{self.title}.docx"
            if not filename.endswith(".docx"):
                filename += ".docx"

            filepath = os.path.join(self.output_dir, filename)
            self.document.save(filepath)
            print(f"✅ DOCX文档已保存：{filepath}")
            return filepath

        # 将docx转换为pdf
        def convert_to_pdf(self, docx_path=None, pdf_filename=None):
            """将docx转换为pdf"""
            if not docx_path:
                docx_path = self.save_docx()

            if not pdf_filename:
                pdf_filename = os.path.splitext(os.path.basename(docx_path))[0] + ".pdf"

            pdf_path = os.path.join(self.output_dir, pdf_filename)

            # 常见wkhtmltopdf安装路径
            common_paths = [
                r"D:\soft\wktopdf\wkhtmltopdf\bin\wkhtmltopdf.exe"
            ]

            # 自动查找可用路径
            wkhtml_path = None
            for path in common_paths:
                if os.path.exists(path):
                    wkhtml_path = path
                    break

            if not wkhtml_path:
                print("❌ 未找到wkhtmltopdf！请检查安装路径")
                return None

            try:
                config = pdfkit.configuration(wkhtmltopdf=wkhtml_path)
                options = {
                    'page-size': 'A4',
                    'encoding': 'UTF-8',
                    'no-outline': None,
                    'quiet': ''
                }
                pdfkit.from_file(docx_path, pdf_path, configuration=config, options=options)
                print(f"✅ PDF文档已保存：{pdf_path}")
                return pdf_path
            except Exception as e:
                print(f"❌ PDF转换失败：{str(e)}")
                return None

        # 添加文档标题
        def add_title(self):
            # 大标题：20pt + 居中
            title_para = self.document.add_heading(self.title, 0)
            title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            title_run = title_para.runs[0]
            title_run.font.size = self.title_font_size  # 20pt
            title_run.font.bold = True

            # 日期：11pt + 与标题间距12pt
            # date_para = self.document.add_paragraph(datetime.now().strftime("%Y年%m月%d日"))
            # date_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            # date_para.paragraph_format.space_before = Pt(12)
            # self.document.add_page_break()  分页

        # 添加章节标题
        def add_chapter(self, chapter_num, title):
            """添加章节标题"""
            self.document.add_heading(f"第{chapter_num}章 {title}", level=1)

        # 创建临时图片
        def _create_temp_image(self):
            """创建临时图片"""
            temp_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
            temp_path = temp_file.name
            temp_file.close()
            self.temp_images.append(temp_path)
            return temp_path

        # 清理临时图片
        def clean_temp_files(self):
            """清理临时图片"""
            for path in self.temp_images:
                try:
                    os.remove(path)
                except Exception as e:
                    print(f"⚠️  临时文件清理失败：{path}（错误：{str(e)}）")

        # 图表生成函数
        def add_text_content(self, content):
            para = self.document.add_paragraph(content)
            # 段落前添加3pt间距，避免与上一个元素拥挤
            para.paragraph_format.space_before = Pt(3)

        # 柄图1
        def add_discourse_form_pie(self, discourse_data, title="话语形式分布饼图"):
            # 定义目标标签顺序
            target_labels = ["反馈", "管理", "陈述", "提问", "回答"]
            target_values = [0.0] * len(target_labels)
            label_index_map = {label: idx for idx, label in enumerate(target_labels)}

            # 解析输入数据
            for item in discourse_data.get("classifications", []):
                category_name = item.get("primary_category_name", "")
                percent_str = item.get("precent", "0.00%")

                # 处理百分比
                try:
                    percent_value = float(percent_str.strip('%'))
                except (ValueError, AttributeError):
                    percent_value = 0.0

                if category_name in label_index_map:
                    target_values[label_index_map[category_name]] = percent_value

            # 数据验证
            if sum(target_values) == 0:
                self.document.add_paragraph("⚠️ 无有效话语形式分析数据可展示")
                return

            # 配置样式
            colors = ["#FF6B6B", "#4ECDC4", "#45B7D1", "#96CEB4", "#FECA57"]
            plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']
            plt.rcParams['axes.unicode_minus'] = False

            # 1. 核心调整：缩小画布尺寸（从15cm→8cm，适配A4小空间）
            cm_to_inch = 0.3937
            pie_size_cm = 8  # 饼图主体尺寸（8cm，原15cm）
            fig_size = pie_size_cm * cm_to_inch  # 转换为英寸
            # 画布高度略大于饼图尺寸，预留标题和图例空间
            fig, ax = plt.subplots(figsize=(fig_size, fig_size + 0.8))

            # 绘制饼图（同步缩小字体，匹配小尺寸）
            explode = (0.05, 0, 0, 0, 0)  # 保持突出"反馈"类别的效果
            wedges, texts, autotexts = ax.pie(
                target_values,
                labels=target_labels,
                colors=colors,
                autopct='%1.1f%%',
                explode=explode,
                startangle=90,
                # 2. 缩小标签字体（原12→9号）
                textprops={'fontsize': 9, 'fontweight': 'bold'},
                wedgeprops={'edgecolor': 'white', 'linewidth': 1.5}  # 边框略窄，适配小饼图
            )

            # 3. 缩小百分比文字（原11→8号）
            for autotext in autotexts:
                autotext.set_color('white')
                autotext.set_fontsize(8)
                autotext.set_fontweight('bold')

            # 4. 缩小图例并优化布局（避免占用过多空间）
            legend_elements = [plt.Rectangle((0, 0), 1, 1, facecolor=color, edgecolor='white', linewidth=1.5)
                               for color in colors]
            plt.legend(
                legend_elements,
                target_labels,
                loc='center',
                bbox_to_anchor=(0.5, -0.15),  # 上移图例，缩短纵向占用
                fontsize=8,  # 图例字体缩小（原11→8号）
                ncol=len(target_labels),  # 横向排列保持不变
                frameon=False,
                columnspacing=1.2,  # 减小列间距，避免图例过宽
                handletextpad=0.5  # 减小图例符号与文字间距
            )

            # 5. 缩小标题并减少边距（原14→12号，pad原15→10）
            ax.set_title(title, fontsize=12, fontweight='bold', pad=10)
            ax.axis('equal')  # 保证饼图为正圆形

            # 保存并添加到文档
            temp_path = self._create_temp_image()
            plt.tight_layout()  # 自动压缩布局间距
            plt.savefig(temp_path, bbox_inches='tight', dpi=150, facecolor='white')
            plt.close()

            # 文档中插入标题和图片（保持居中，按缩小后的尺寸插入）
            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)

            img_para = self.document.add_paragraph()
            img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            img_run = img_para.add_run()
            img_run.add_picture(temp_path, width=Inches(fig_size))  # 按8cm对应的尺寸插入

        # 话语功能一级指标饼图
        def add_discourse_function_pie(self, discourse_data, title="话语功能一级指标占比饼图"):
            """生成话语功能一级指标饼图（知识理解、表达交流、实践应用、创造迁移）"""
            # 定义一级指标标签及对应颜色
            primary_labels = ["知识理解", "表达交流", "实践应用", "创造迁移"]
            colors = ["#3498db", "#2ecc71", "#f39c12", "#e74c3c"]

            # 提取数据
            values = [0.0] * len(primary_labels)
            label_map = {label: idx for idx, label in enumerate(primary_labels)}

            for item in discourse_data.get("classifications", []):
                name = item.get("primary_category_name", "")
                ratio = item.get("ratio", 0.0)
                if name in label_map:
                    try:
                        values[label_map[name]] = float(ratio)
                    except (ValueError, TypeError):
                        continue

            # 数据验证
            if sum(values) == 0:
                self.document.add_paragraph("⚠️ 无有效话语功能一级指标数据可展示")
                return

            # 配置样式
            plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']
            plt.rcParams['axes.unicode_minus'] = False

            # 创建饼图 - 缩小画布尺寸，从(8,8)改为(5,5)
            fig, ax = plt.subplots(figsize=(5, 5))
            wedges, texts, autotexts = ax.pie(
                values,
                labels=primary_labels,
                colors=colors,
                autopct='%1.1f%%',
                startangle=90,
                explode=(0.05, 0, 0, 0),  # 突出显示第一个指标
                textprops={'fontsize': 10, 'fontweight': 'bold'},  # 适当减小字体
                wedgeprops={'edgecolor': 'white', 'linewidth': 1.5}  # 略微减细边框
            )

            # 优化百分比标签
            for autotext in autotexts:
                autotext.set_color('white')
                autotext.set_fontweight('bold')
                autotext.set_fontsize(9)  # 减小百分比标签字体

            # 减小标题字体和间距
            ax.set_title(title, fontsize=12, fontweight='bold', pad=15)
            ax.axis('equal')

            # 保存并添加到文档
            temp_path = self._create_temp_image()
            plt.savefig(temp_path, bbox_inches='tight', dpi=150, facecolor='white')
            plt.close()

            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)

            # 优化：缩小插入文档时的图像宽度
            img_para = self.document.add_paragraph()
            img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER  # 居中
            img_run = img_para.add_run()
            # 减小图像宽度，例如设置为原来的60-70%
            reduced_width = self.MAX_IMG_WIDTH * 0.6
            img_run.add_picture(temp_path, width=reduced_width)

        # 话语功能一级指标对比图（柱形图+折线图）
        def add_discourse_function_primary_chart(self, discourse_data, title="话语功能一级指标与优质课对比"):
            """生成一级指标对比图表：柱状图显示当前占比，折线图显示优质课指标"""
            # 定义一级指标标签
            primary_labels = ["知识理解", "表达交流", "实践应用", "创造迁移"]
            current_values = [0.0] * len(primary_labels)
            excellent_values = [0.0] * len(primary_labels)
            label_map = {label: idx for idx, label in enumerate(primary_labels)}

            # 提取数据
            for item in discourse_data.get("classifications", []):
                name = item.get("primary_category_name", "")
                if name in label_map:
                    idx = label_map[name]
                    # 当前课程占比
                    try:
                        current_values[idx] = float(item.get("ratio", 0.0))
                    except (ValueError, TypeError):
                        pass
                    # 优质课指标
                    try:
                        excellent_values[idx] = float(item.get("Quality_lessons", 0.0))
                    except (ValueError, TypeError):
                        pass

            # 数据验证
            if sum(current_values) == 0 and sum(excellent_values) == 0:
                self.document.add_paragraph("⚠️ 无有效话语功能一级指标数据可展示")
                return

            # 配置样式
            plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']
            x = np.arange(len(primary_labels))
            width = 0.4

            # 创建图表
            fig, ax1 = plt.subplots(figsize=(10, 6))

            # 柱状图（当前课程）
            bars = ax1.bar(
                x - width / 2,
                current_values,
                width,
                label='当前课程占比',
                color='#3498db',
                edgecolor='black'
            )

            # 柱状图标签
            for bar in bars:
                height = bar.get_height()
                ax1.annotate(f'{height:.1f}',
                             xy=(bar.get_x() + bar.get_width() / 2, height),
                             xytext=(0, 3),
                             textcoords="offset points",
                             ha='center', va='bottom',
                             fontsize=10, fontweight='bold')

            # 折线图（优质课指标）
            ax2 = ax1.twinx()
            ax2.plot(
                x,
                excellent_values,
                color='#e74c3c',
                marker='o',
                linestyle='--',
                linewidth=2,
                markersize=8,
                label='优质课指标'
            )

            # 折线图标签
            for i, v in enumerate(excellent_values):
                ax2.annotate(f'{v:.0f}',
                             xy=(i, v),
                             xytext=(0, 5),
                             textcoords="offset points",
                             ha='center', va='bottom',
                             fontsize=10, fontweight='bold',
                             color='#e74c3c')

            # 配置坐标轴
            ax1.set_xlabel('话语功能一级指标', fontsize=12)
            ax1.set_ylabel('当前课程占比', fontsize=12, color='#3498db')
            ax2.set_ylabel('优质课指标', fontsize=12, color='#e74c3c')
            ax1.set_xticks(x)
            ax1.set_xticklabels(primary_labels, fontsize=10)

            # 合并图例
            lines1, labels1 = ax1.get_legend_handles_labels()
            lines2, labels2 = ax2.get_legend_handles_labels()
            ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper left', fontsize=10)

            ax1.set_title(title, fontsize=14, fontweight='bold', pad=20)
            plt.tight_layout()

            # 保存并添加到文档
            temp_path = self._create_temp_image()
            plt.savefig(temp_path, bbox_inches='tight', dpi=150, facecolor='white')
            plt.close()

            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)
            self.document.add_picture(temp_path, width=Inches(7))

        def add_speech_speed_chart(self, other_discourse_data, title="课堂堂语速分布折线线图"):
            """
            绘制课堂语速折线分布图，纵轴为时间（分钟），纵轴为语速等级（快、中、慢）

            参数说明：
            - other_discourse_data: 其他话语分析结果数据（包含"other_discourse_analysis"键）
            - title: 图表标题
            """
            # 1. 解析语速数据
            try:
                # 若输入为字符串格式，先进行JSON解析
                if isinstance(other_discourse_data, str):
                    other_discourse_data = json.loads(other_discourse_data)

                # 提取语速数据列表（单位：字/分钟）
                speed_data = other_discourse_data.get("other_discourse_analysis", {}).get("speak_speed", [])

                # 数据验证
                if not speed_data or not all(isinstance(x, (int, float)) for x in speed_data):
                    self.document.add_paragraph("⚠️ 无有效语速数据可展示")
                    return
            except (json.JSONDecodeError, TypeError):
                self.document.add_paragraph("⚠️ 语速数据解析失败")
                return

            # 2. 定义语速等级划分标准（可根据实际情况调整）
            def get_speed_level(speed):
                if speed < 120:
                    return "慢"
                elif 120 <= speed <= 200:
                    return "中"
                else:
                    return "快"

            # 3. 处理数据：生成时间轴（分钟）和对应等级
            time_points = list(range(1, len(speed_data) + 1))  # 第1分钟、第2分钟...
            speed_levels = [get_speed_level(s) for s in speed_data]

            # 4. 配置图表样式
            plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']
            plt.rcParams['axes.unicode_minus'] = False

            # 创建图表
            fig, ax = plt.subplots(figsize=(10, 6))

            # 5. 绘制折线图（带标记点）
            # 为不同语速等级分配颜色
            color_map = {"慢": "#3498db", "中": "#2ecc71", "快": "#e74c3c"}
            colors = [color_map[level] for level in speed_levels]

            # 绘制折线
            ax.plot(
                time_points,
                speed_data,
                color="#7f8c8d",
                linestyle="-",
                linewidth=2,
                zorder=1  # 折线置于底层
            )

            # 绘制带颜色的标记点（表示不同等级）
            scatter = ax.scatter(
                time_points,
                speed_data,
                c=colors,
                s=80,  # 点大小
                edgecolors="white",
                linewidth=1.5,
                zorder=2  # 标记点置于上层
            )

            # 6. 添加数据标签（显示具体语速值）
            for i, (time, speed) in enumerate(zip(time_points, speed_data)):
                ax.annotate(
                    f"{speed}字/分",
                    xy=(time, speed),
                    xytext=(0, 10),  # 偏移量
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    fontsize=9,
                    fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.3", fc="white", ec=colors[i], alpha=0.8)
                )

            # 7. 配置坐标轴
            ax.set_xlabel("时间（分钟）", fontsize=12)
            ax.set_ylabel("语速（字/分钟）", fontsize=12)
            ax.set_xticks(time_points)
            ax.set_xticklabels([f"{t}" for t in time_points], fontsize=10)

            # 添加网格线
            ax.grid(axis="y", linestyle="--", alpha=0.7)

            # 设置标题
            ax.set_title(title, fontsize=14, fontweight="bold", pad=20)

            # 添加图例（显示快、中、慢对应的颜色）
            legend_elements = [
                plt.Line2D([0], [0], marker='o', color='w', markerfacecolor=color_map["快"],
                           markersize=10, label='快 (>200字/分)'),
                plt.Line2D([0], [0], marker='o', color='w', markerfacecolor=color_map["中"],
                           markersize=10, label='中 (120-200字/分)'),
                plt.Line2D([0], [0], marker='o', color='w', markerfacecolor=color_map["慢"],
                           markersize=10, label='慢 (<120字/分)')
            ]
            ax.legend(handles=legend_elements, loc="upper right", fontsize=10)

            # 8. 保存图表并添加到文档
            plt.tight_layout()
            temp_path = self._create_temp_image()
            plt.savefig(temp_path, bbox_inches="tight", dpi=150, facecolor="white")
            plt.close()

            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)
            self.document.add_picture(temp_path, width=Inches(7))

        # 添加饼图
        def add_pie_chart(self, labels, sizes, title="饼图"):
            """添加饼图，增大圆形大小，显示标签和数值，颜色提示在下方"""
            # 设置饼图大小为3x3英寸
            fig_size = 4
            fig, ax = plt.subplots(figsize=(fig_size, fig_size))

            # 绘制饼图，增大圆形比例
            wedges, texts, autotexts = ax.pie(
                sizes,
                labels=labels,  # 显示标签
                autopct='%1.1f%%',  # 显示百分比
                startangle=90,
                textprops={'fontsize': 9},
                pctdistance=0.85,  # 百分比标签距离中心的距离
                labeldistance=1.05  # 类别标签距离中心的距离
            )
            ax.axis('equal')
            plt.title(title, fontsize=11, pad=10)

            # 调整子图边距，减少空白区域
            plt.subplots_adjust(left=0.1, right=0.9, top=0.85, bottom=0.25)

            # 颜色图例处理
            legend_elements = []
            for i in range(len(wedges)):
                color = wedges[i].get_facecolor()
                if len(color) == 3:
                    color = (*color, 1.0)
                legend_elements.append(
                    plt.Rectangle((0, 0), 1, 1, facecolor=color, edgecolor='black')
                )

            # 底部图例
            plt.legend(legend_elements, labels, loc='center', bbox_to_anchor=(0.5, -0.1),
                       fontsize=8, ncol=min(3, len(labels)))

            # 保存图表
            temp_path = self._create_temp_image()
            plt.savefig(temp_path, bbox_inches='tight', dpi=150)
            plt.close()

            # 添加到文档
            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)

            # 图像居中
            img_para = self.document.add_paragraph()
            img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            img_run = img_para.add_run()
            img_run.add_picture(temp_path, width=Inches(fig_size))

        # 添加柱状图
        def add_bar_chart(self, categories, values1, values2, label1="数据组1", label2="数据组2", title="分组柱状图",
                          color1='#1f77b4', color2='#ff7f0e'):
            """
            添加分组柱状图（一个类别对应两个柱形），优化尺寸和柱形宽度

            参数说明：
            - categories: 横轴类别列表（如 ["A", "B", "C"]）
            - values1: 第一组数据（与categories长度相同）
            - values2: 第二组数据（与categories长度相同）
            - label1: 第一组数据的标签（用于图例）
            - label2: 第二组数据的标签（用于图例）
            - title: 图表标题
            - color1: 第一组柱形的颜色
            - color2: 第二组柱形的颜色
            """
            # 验证输入数据长度匹配
            if len(categories) != len(values1) or len(categories) != len(values2):
                print("❌ 类别与数据长度不匹配")
                return

            # 设置图表尺寸（长度3，高度2）
            fig, ax = plt.subplots(figsize=(6, 4))

            # 优化柱形宽度（根据类别数量动态调整，避免过宽）
            bar_width = 0.25 if len(categories) <= 5 else 0.2
            index = np.arange(len(categories))  # 类别索引

            # 绘制两组柱形
            bars1 = ax.bar(index - bar_width / 2, values1, bar_width,
                           label=label1, color=color1, alpha=0.8, edgecolor='white', linewidth=0.5)
            bars2 = ax.bar(index + bar_width / 2, values2, bar_width,
                           label=label2, color=color2, alpha=0.8, edgecolor='white', linewidth=0.5)

            # 添加标题和标签（调整字体大小适配小尺寸图表）
            ax.set_title(title, fontsize=8, pad=5)
            ax.set_xticks(index)
            ax.set_xticklabels(categories, rotation=0, ha='center', fontsize=6)  # 不旋转标签
            ax.tick_params(axis='y', labelsize=6)  # 纵轴刻度字体

            # 显示图例（缩小尺寸和位置）
            ax.legend(fontsize=5, loc='upper right', bbox_to_anchor=(1.15, 1.1), borderaxespad=0)

            # 添加网格线使数据更易读（弱化网格）
            ax.grid(axis='y', linestyle='--', alpha=0.4, linewidth=0.5)

            # 移除顶部和右侧边框，使图表更简洁
            ax.spines['top'].set_visible(False)
            ax.spines['right'].set_visible(False)

            # 调整布局避免标签被截断
            plt.tight_layout()

            # 保存到临时文件（提高DPI保证清晰度）
            temp_path = self._create_temp_image()
            plt.savefig(temp_path, bbox_inches='tight', dpi=200)
            plt.close()

            # 添加到文档
            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)

            # 图像居中显示
            img_para = self.document.add_paragraph()
            img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            img_run = img_para.add_run()
            img_run.add_picture(temp_path, width=Inches(3))  # 使用设定的宽度

        # 添加时序图
        def add_student_action_timeline(self, stu_action_list, action_mapping=None, title="学生行为时序图",
                                        ylabel="行为类型"):
            """
            生成学生行为时序图（确保显示纵轴标签，处理零值和空数据）

            参数说明：
            - stu_action_list: 行为数据列表
            - action_mapping: 类型映射字典
            - title: 图表标题
            - ylabel: 纵轴总标签
            """
            # A4纸张适配尺寸（厘米转英寸）
            cm_to_inch = 0.3937
            # 调整为横向8cm，纵向10cm
            fig_width = 15 * cm_to_inch  # 8cm宽度
            fig_height = 10 * cm_to_inch  # 10cm高度

            # 确保action_mapping至少是个空字典
            action_mapping = action_mapping or {}

            # 验证输入数据
            if not isinstance(stu_action_list, list):
                self.document.add_paragraph("⚠️ 学生行为数据格式错误，应为列表类型")
                stu_action_list = []

            # 数据预处理与验证
            processed = []
            all_times = []
            type_total_duration = {}
            valid_data = False

            # 即使没有数据，也保留映射中的所有类型
            all_types_from_mapping = set(action_mapping.keys())
            all_types_from_data = set()

            for idx, action in enumerate(stu_action_list):
                try:
                    # 验证必要字段
                    if not isinstance(action, dict):
                        raise ValueError(f"数据项不是字典: {action}")

                    required_fields = ["startTime", "endTime", "type"]
                    if not all(k in action for k in required_fields):
                        missing = [k for k in required_fields if k not in action]
                        raise ValueError(f"缺少必要字段: {missing}")

                    # 解析时间和类型
                    start = float(action["startTime"]) if action["startTime"] not in [None, ""] else 0
                    end = float(action["endTime"]) if action["endTime"] not in [None, ""] else 0
                    action_type = int(action["type"]) if action["type"] not in [None, ""] else -1

                    all_types_from_data.add(action_type)

                    # 处理时间异常
                    if end <= start:
                        # 确保至少有1秒的显示长度
                        start = max(0, start)
                        end = start + 1
                        print(f"警告: 修正异常时间数据（索引{idx}）: start={start}, end={end}")

                    duration = end - start
                    if duration <= 0:
                        duration = 1  # 强制最小1秒的持续时间
                        end = start + duration
                        print(f"警告: 修正零或负持续时间（索引{idx}）为1秒")

                    valid_data = True

                    # 累计每种行为的总时长
                    if action_type in type_total_duration:
                        type_total_duration[action_type] += duration
                    else:
                        type_total_duration[action_type] = duration

                    # 获取映射的类别信息
                    if action_type in action_mapping:
                        type_info = action_mapping[action_type]
                        name = type_info.get("name", f"类型{action_type}")
                        color = type_info.get("color", "#cccccc")
                    else:
                        name = f"未映射类型({action_type})"
                        color = "#cccccc"

                    processed.append({
                        "start": start,
                        "end": end,
                        "duration": duration,
                        "type": action_type,
                        "name": name,
                        "color": color
                    })
                    all_times.extend([start, end])

                except Exception as e:
                    print(f"处理数据时出错（索引{idx}）: {str(e)}")
                    continue

            # 确保包含映射中定义的所有类型，即使没有数据
            all_types = all_types_from_mapping.union(all_types_from_data)
            # 为没有数据的类型初始化时长为0
            for action_type in all_types:
                if action_type not in type_total_duration:
                    type_total_duration[action_type] = 0

            # 计算总时长和各类别的占比
            total_duration = sum(type_total_duration.values())
            type_percentage = {}
            for t, d in type_total_duration.items():
                type_percentage[t] = (d / total_duration) * 100 if total_duration > 0 else 0

            # 时间轴范围处理
            if not all_times:
                # 如果没有时间数据，创建一个默认范围
                min_t, max_t = 0, 10  # 显示10秒的默认范围
            else:
                min_t, max_t = min(all_times), max(all_times)

            margin = (max_t - min_t) * 0.1 if max_t > min_t else 1
            x_range = [min_t - margin, max_t + margin]

            # 创建图表
            fig, ax = plt.subplots(figsize=(fig_width, fig_height))

            # 纵轴位置映射（按类别名称排序）
            def get_type_name(t):
                if t in action_mapping and "name" in action_mapping[t]:
                    return action_mapping[t]["name"]
                return f"类型{t}"

            unique_types = sorted(all_types, key=lambda x: get_type_name(x))
            type_pos = {t: i + 1 for i, t in enumerate(unique_types)}

            # 绘制行为条
            for action in processed:
                ax.barh(
                    y=type_pos[action["type"]],
                    width=action["duration"],
                    left=action["start"],
                    height=0.3,  # 细柱形
                    color=action["color"],
                    alpha=0.8,
                    edgecolor="#333"
                )

            # 纵轴设置（确保显示所有标签，包括没有数据的类型）
            ytick_labels = []
            for t in unique_types:
                # 获取类型名称
                if t in action_mapping and "name" in action_mapping[t]:
                    name = action_mapping[t]["name"]
                else:
                    name = f"未映射类型({t})"

                # 获取占比
                percentage = type_percentage.get(t, 0)
                ytick_labels.append(f"{name} ({percentage:.1f}%)")

            ax.set_yticks([type_pos[t] for t in unique_types])
            ax.set_yticklabels(ytick_labels, fontsize=12, fontweight="bold")
            ax.set_ylabel(ylabel, fontsize=14, labelpad=10)

            # 横轴设置
            ax.set_xlim(x_range)
            ax.set_xlabel("时间（秒）", fontsize=14)

            # 时间格式化
            def format_seconds(s, _):
                return f"{s:.0f}"

            ax.xaxis.set_major_formatter(plt.FuncFormatter(format_seconds))

            plt.xticks(rotation=45, ha="right", fontsize=12)

            # 标题设置
            ax.set_title(title, fontsize=16, pad=15)

            # 添加底部浅色网状线
            ax.grid(axis="x", linestyle="--", alpha=0.3, color="#999999")

            # 调整布局
            plt.tight_layout()

            # 保存并添加到文档
            try:
                temp_path = self._create_temp_image()
                plt.savefig(temp_path, bbox_inches="tight", dpi=150)
                plt.close()

                title_para = self.document.add_paragraph(title)
                title_para.runs[0].font.bold = True
                title_para.paragraph_format.space_after = Pt(3)

                self.document.add_picture(temp_path, width=Inches(fig_width))
            except Exception as e:
                self.document.add_paragraph(f"⚠️ 图表生成失败: {str(e)}")
                print(f"图表生成错误: {str(e)}")

        # 添加点状分布图
        def add_scatter_plot(self, patrol_list, title="教室人员分布与区域划分图"):
            """
            添加上下分区的教室人员分布图，上半部分为教师区域，下半部分为学生区域
            """
            if not patrol_list:
                self.document.add_paragraph("无巡逻数据可展示")
                return

            # 1. 缩小画布尺寸（从6x4英寸调整为5x3.5英寸，更适配A4）
            # A4横向约8.27英寸，纵向约11.69英寸，5x3.5英寸的画布不会超出边界
            fig, ax = plt.subplots(figsize=(5, 3.5))

            # 优化颜色方案（高对比度）
            student_color = '#3498db'  # 学生点颜色（亮蓝色）
            teacher_color = '#e74c3c'  # 教师点颜色（亮红色）
            student_area_color = '#e6f7ff'  # 学生区域底色（浅蓝色）
            teacher_area_color = '#fff2e8'  # 教师区域底色（浅红色）
            split_line_color = '#999999'  # 分区线颜色

            # 2. 适当缩小点的大小（避免画布缩小时点过于拥挤）
            student_size = 100  # 学生点大小（原120）
            teacher_size = 140  # 教师点大小（原160）
            point_border_width = 1.2  # 点边框宽度（原1.5，略窄更协调）
            marker = 'o'

            # 收集所有点数据
            all_points = []
            for patrol in patrol_list:
                centers = patrol.get('center', [])
                for (x, y) in centers:
                    all_points.append((x, y))

            # 计算整体坐标范围
            if all_points:
                x_coords, y_coords = zip(*all_points)
                x_min, x_max = min(x_coords), max(x_coords)
                y_min, y_max = min(y_coords), max(y_coords)

                # 计算边距（保持逻辑不变）
                x_margin = (x_max - x_min) * 0.1 if x_max != x_min else 10
                y_margin = (y_max - y_min) * 0.1 if y_max != y_min else 10

                # 扩展坐标范围
                x_total_min, x_total_max = x_min - x_margin, x_max + x_margin
                y_total_min, y_total_max = y_min - y_margin, y_max + y_margin

                # 计算中间分割线
                mid_y = (y_total_min + y_total_max) / 2
            else:
                # 默认坐标范围
                x_total_min, x_total_max = 0, 1000
                y_total_min, y_total_max = 0, 600
                mid_y = 300  # 默认中间线

            # 绘制上下分区背景（逻辑不变）
            student_area = Rectangle(
                (x_total_min, y_total_min),
                x_total_max - x_total_min,
                mid_y - y_total_min,
                fill=True,
                alpha=0.6,
                color=student_area_color,
                edgecolor='none'
            )
            ax.add_patch(student_area)

            teacher_area = Rectangle(
                (x_total_min, mid_y),
                x_total_max - x_total_min,
                y_total_max - mid_y,
                fill=True,
                alpha=0.6,
                color=teacher_area_color,
                edgecolor='none'
            )
            ax.add_patch(teacher_area)

            # 绘制分区线（逻辑不变）
            ax.axhline(y=mid_y, color=split_line_color, linestyle='--', linewidth=2)

            # 3. 缩小区域文字大小（适配小画布）
            ax.text(
                x_total_min + (x_total_max - x_total_min) * 0.05,
                mid_y + (y_total_max - mid_y) * 0.5,
                "教师区域",
                fontsize=12,  # 原14，缩小2号
                fontweight='bold',
                color='#c0392b',
                bbox=dict(facecolor='white', alpha=0.7, boxstyle='round,pad=0.4')  # 缩小文字框内边距
            )

            ax.text(
                x_total_min + (x_total_max - x_total_min) * 0.05,
                y_total_min + (mid_y - y_total_min) * 0.5,
                "学生区域",
                fontsize=12,  # 原14，缩小2号
                fontweight='bold',
                color='#2980b9',
                bbox=dict(facecolor='white', alpha=0.7, boxstyle='round,pad=0.4')
            )

            # 重新遍历数据绘制轨迹点（逻辑不变，点大小已调整）
            for patrol in patrol_list:
                region_type = patrol.get('teaRegion', -1)
                centers = patrol.get('center', [])

                for (x, y) in centers:
                    if region_type == 1:  # 教师点
                        point_color = teacher_color
                        size = teacher_size
                        zorder = 3
                    else:  # 学生点
                        point_color = student_color
                        size = student_size
                        zorder = 2

                    ax.scatter(
                        x, y,
                        color=point_color,
                        alpha=0.85,
                        s=size,
                        marker=marker,
                        edgecolor='white',
                        linewidth=point_border_width,
                        zorder=zorder
                    )

            # 设置坐标轴范围（逻辑不变）
            ax.set_xlim(x_total_min, x_total_max)
            ax.set_ylim(y_total_min, y_total_max)

            # 4. 缩小标题和轴标签字体（适配小画布）
            ax.set_title(title, fontsize=14, pad=15)  # 原16，缩小2号；原pad=20，减少边距
            ax.set_xlabel("X坐标", fontsize=11)  # 原12，缩小1号
            ax.set_ylabel("Y坐标", fontsize=11)  # 原12，缩小1号
            ax.grid(True, linestyle='--', alpha=0.3)
            ax.set_aspect('equal', adjustable='box')

            # 5. 缩小图例字体和点大小（避免图例溢出）
            ax.scatter([], [], color=student_color, s=80, marker=marker,  # 图例点大小缩小为80
                       edgecolor='white', linewidth=point_border_width, label='学生位置')
            ax.scatter([], [], color=teacher_color, s=120, marker=marker,  # 图例点大小缩小为120
                       edgecolor='white', linewidth=point_border_width, label='教师位置')
            ax.legend(loc='upper right', fontsize=9)  # 原10，缩小1号

            # 保存图表（逻辑不变）
            temp_path = self._create_temp_image()
            plt.tight_layout()  # 自动调整元素间距，避免溢出
            plt.savefig(temp_path, bbox_inches='tight', dpi=150)
            plt.close()

            # 6. 缩小插入文档的图片宽度（从7英寸调整为5.5英寸，确保适配A4）
            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)
            self.document.add_picture(temp_path, width=Inches(5.5))  # 原7英寸，缩小至5.5英寸

        def add_teacher_attention_rect_chart(self, attention_data, title="教师课堂注意力方向分布"):
            """
            绘制教师注意力随时间分布的序列图，适配A4页面
            """
            if not attention_data:
                self.document.add_paragraph("无注意力数据可展示")
                return

            directions = [
                "tea_face_upperLeft_num", "tea_face_up_num", "tea_face_upperRight_num",
                "tea_face_left_num", "tea_face_right_num",
                "tea_face_lowerLeft_num", "tea_face_down_num", "tea_face_lowerRight_num"
            ]
            direction_labels = [
                "左上", "上", "右上",
                "左", "右",
                "左下", "下", "右下"
            ]
            colors = plt.cm.tab10.colors[:len(directions)]

            times = sorted([float(t) for t in attention_data.keys()])

            # 1. 缩小画布尺寸，从10x8调整为8x6，更适合A4页面
            fig, ax = plt.subplots(figsize=(8, 6))

            for idx, dir in enumerate(directions):
                dir_values = [attention_data[str(int(t))].get(dir, 0) for t in times]
                ax.scatter(
                    times,
                    [idx] * len(times),
                    s=[v * 20 for v in dir_values],  # 保持点大小系数
                    color=colors[idx],
                    alpha=0.7,
                    label=direction_labels[idx]
                )

            # 2. 优化时间刻度显示，避免拥挤
            if len(times) > 8:  # 如果时间点过多，只显示部分
                step = max(1, len(times) // 8)
                ax.set_xticks(times[::step])
            else:
                ax.set_xticks(times)

            # 3. 调整字体大小
            ax.set_yticks(range(len(directions)))
            ax.set_yticklabels(direction_labels, fontsize=10)  # 缩小纵轴标签字体
            ax.set_xlabel("时间（分钟）", fontsize=11)  # 缩小x轴标签
            ax.set_ylabel("注意力方向", fontsize=11)  # 缩小y轴标签
            ax.set_title(title, fontsize=13, pad=15)  # 缩小标题并减少边距
            ax.grid(True, linestyle='--', alpha=0.6)
            ax.legend(loc='upper right', fontsize=9)  # 缩小图例

            plt.tight_layout()
            temp_path = self._create_temp_image()
            plt.savefig(temp_path, bbox_inches='tight', dpi=150)
            plt.close()

            # 4. 缩小插入文档的图片宽度，从7英寸调整为6英寸
            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)
            self.document.add_picture(temp_path, width=Inches(6))

        def add_discourse_function_chart(self, discourse_data, title="话语功能二级指标与优质课对比分析"):
            """
            适配“话语功能分析结果”的二级指标对比图表：
            柱状图显示当前课程占比（ratio），折线图显示优质课指标（Quality_lessons）

            参数说明：
            - discourse_data: 话语功能分析数据（需包含"classifications"键，格式同用户提供）
            - title: 图表标题
            """
            # 1. 定义当前数据中的二级指标标签（从用户数据中提取，确保完全匹配）
            target_labels = [
                "观察记忆", "概括理解", "说明论证",  # 知识理解下的二级指标
                "经历经验", "主观看法", "情感态度",  # 表达交流下的二级指标
                "分析计算", "推测解释", "简单问题解决",  # 实践应用下的二级指标
                "综合问题解决", "猜想探究", "发现创新"  # 创造迁移下的二级指标
            ]
            current_values = [0.0] * len(target_labels)  # 当前课程占比（ratio）
            excellent_values = [0.0] * len(target_labels)  # 优质课指标（Quality_lessons）
            label_index_map = {label: idx for idx, label in enumerate(target_labels)}  # 标签-索引映射

            # 2. 解析数据：提取二级指标的ratio和Quality_lessons
            for primary_item in discourse_data.get("classifications", []):
                # 遍历每个一级分类下的二级分类
                secondary_list = primary_item.get("secondary_classifications", [])
                for secondary_item in secondary_list:
                    # 获取当前二级指标的名称、当前占比、优质课指标
                    sec_label = secondary_item.get("secondary_category_name", "")
                    sec_ratio = secondary_item.get("ratio", 0.0)  # 当前课程占比（无%符号，直接用数值）
                    sec_quality = secondary_item.get("Quality_lessons", 0.0)  # 优质课指标

                    # 验证数据类型（避免非数值数据导致错误）
                    try:
                        sec_ratio = float(sec_ratio)
                        sec_quality = float(sec_quality)
                    except (ValueError, TypeError):
                        sec_ratio = 0.0
                        sec_quality = 0.0

                    # 若当前二级标签在目标列表中，更新对应位置数据
                    if sec_label in label_index_map:
                        idx = label_index_map[sec_label]
                        current_values[idx] = sec_ratio
                        excellent_values[idx] = sec_quality

            # 3. 数据有效性检查
            if sum(current_values) == 0 and sum(excellent_values) == 0:
                self.document.add_paragraph("⚠️ 未读取到有效话语功能二级指标数据")
                return

            # 4. 图表样式配置（解决中文显示、布局优化）
            plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']  # 中文支持
            plt.rcParams['axes.unicode_minus'] = False  # 负号显示正常
            x = np.arange(len(target_labels))  # 横轴标签位置
            bar_width = 0.4  # 柱状图宽度（避免拥挤）

            # 5. 创建双轴图表（左轴：柱状图，右轴：折线图）
            fig, ax1 = plt.subplots(figsize=(14, 8))  # 宽屏布局，适配12个二级标签

            # 5.1 左轴：绘制当前课程占比柱状图
            bars = ax1.bar(
                x - bar_width / 2,  # 柱状图位置（左移半宽，与折线图错开）
                current_values,
                bar_width,
                label="当前课程占比",
                color="#2E86AB",  # 蓝色系，区分度高
                edgecolor="#1A5276",  # 深色边框，增强轮廓
                alpha=0.8  # 透明度，避免视觉沉重
            )

            # 为柱状图添加数值标签（仅显示非0值，避免杂乱）
            for bar in bars:
                height = bar.get_height()
                if height > 0.1:  # 过滤极小值标签
                    ax1.annotate(
                        f"{height:.1f}",  # 保留1位小数
                        xy=(bar.get_x() + bar.get_width() / 2, height),
                        xytext=(0, 3),  # 向上偏移3个像素
                        textcoords="offset points",
                        ha="center", va="bottom",
                        fontsize=8,
                        fontweight="bold",
                        color="#1A5276"
                    )

            # 5.2 右轴：绘制优质课指标折线图
            ax2 = ax1.twinx()  # 创建共享横轴的右轴
            line = ax2.plot(
                x,  # 折线图位置（横轴中心）
                excellent_values,
                color="#E74C3C",  # 红色系，与柱状图对比鲜明
                marker="o",  # 圆形标记点，便于定位
                markersize=6,
                linestyle="--",  # 虚线，区分于柱状图
                linewidth=2,
                label="优质课指标"
            )

            # 为折线图添加数值标签（仅显示非0值）
            for i, value in enumerate(excellent_values):
                if value > 0.1:  # 过滤极小值标签
                    ax2.annotate(
                        f"{value:.0f}",  # 优质课指标为整数，保留0位小数
                        xy=(i, value),
                        xytext=(0, 5),  # 向上偏移5个像素
                        textcoords="offset points",
                        ha="center", va="bottom",
                        fontsize=8,
                        fontweight="bold",
                        color="#E74C3C"
                    )

            # 6. 坐标轴与图例配置
            # 横轴：标签旋转45度，避免重叠
            ax1.set_xticks(x)
            ax1.set_xticklabels(target_labels, fontsize=9, rotation=45, ha="right")
            ax1.set_xlabel("话语功能二级指标", fontsize=12, fontweight="bold", labelpad=10)

            # 左轴（当前课程占比）
            ax1.set_ylabel("当前课程占比", fontsize=12, fontweight="bold", color="#2E86AB", labelpad=10)
            ax1.tick_params(axis="y", colors="#2E86AB", labelsize=10)
            ax1.grid(axis="y", linestyle="--", alpha=0.3, color="#2E86AB")  # 网格线辅助读数

            # 右轴（优质课指标）
            ax2.set_ylabel("优质课指标", fontsize=12, fontweight="bold", color="#E74C3C", labelpad=10)
            ax2.tick_params(axis="y", colors="#E74C3C", labelsize=10)

            # 合并图例（左轴+右轴）
            handles1, labels1 = ax1.get_legend_handles_labels()
            handles2, labels2 = ax2.get_legend_handles_labels()
            ax1.legend(
                handles1 + handles2,
                labels1 + labels2,
                loc="upper right",  # 图例位置（右上，不遮挡数据）
                fontsize=10,
                framealpha=0.9  # 图例背景半透明
            )

            # 7. 标题与布局调整
            ax1.set_title(title, fontsize=14, fontweight="bold", pad=20)
            plt.tight_layout()  # 自动调整布局，防止标签被截断

            # 8. 保存图表并添加到文档
            temp_path = self._create_temp_image()
            plt.savefig(
                temp_path,
                bbox_inches="tight",  # 紧凑布局，去除多余空白
                dpi=150,  # 高分辨率，避免模糊
                facecolor="white"  # 白色背景，适配文档
            )
            plt.close()

            # 将图表插入文档
            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)
            self.document.add_picture(temp_path, width=Inches(8.5))  # 适配文档宽度

        # 添加折线面积图
        def add_line_area_chart(self, x_data, y_data, title="折线面积图"):
            """添加折线面积图"""
            fig, ax = plt.subplots(figsize=(8, 6))
            ax.fill_between(x_data, y_data, color="skyblue", alpha=0.4)
            ax.plot(x_data, y_data, color="Slateblue", alpha=0.8, linewidth=2)
            plt.title(title, fontsize=12)

            temp_path = self._create_temp_image()
            plt.savefig(temp_path, bbox_inches='tight', dpi=100)
            plt.close()

            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)
            # 优化2：图像居中 + 强制最大宽度
            img_para = self.document.add_paragraph()
            img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER  # 居中
            img_run = img_para.add_run()
            img_run.add_picture(temp_path, width=self.MAX_IMG_WIDTH)  # 约束宽度

        # 添加词云图
        def add_word_cloud(self, text, title="词云图"):
            """添加词云图"""
            font_path = r"C:\Windows\Fonts\simhei.ttf"
            if not os.path.exists(font_path):
                print(f"⚠️  未找到黑体字体！请确认路径：{font_path}")
                return

            wordcloud = WordCloud(
                font_path=font_path,
                width=800,
                height=400,
                background_color='white',
                max_words=100
            ).generate(text)

            fig, ax = plt.subplots(figsize=(10, 5))
            ax.imshow(wordcloud, interpolation='bilinear')
            ax.axis("off")
            plt.title(title, fontsize=12)

            temp_path = self._create_temp_image()
            plt.savefig(temp_path, bbox_inches='tight', dpi=100)
            plt.close()

            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)
            # 优化2：图像居中 + 强制最大宽度
            img_para = self.document.add_paragraph()
            img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER  # 居中
            img_run = img_para.add_run()
            img_run.add_picture(temp_path, width=self.MAX_IMG_WIDTH)  # 约束宽度

        # 柱形图+折线图
        def add_discourse_combined_chart(self, target_labels, discourse_data, title="话语形式占比与优质课指标对比"):
            """
            生成组合图表：柱状图显示当前课程话语形式占比，折线图显示优质课指标

            参数说明：
            - discourse_data: 话语形式分析数据，格式同前
            - title: 图表标题
            """
            # 1. 定义目标标签顺序（固定为：反馈、管理、陈述、提问、回答）
            current_values = [0.0] * len(target_labels)  # 当前课程百分比
            excellent_values = [0.0] * len(target_labels)  # 优质课百分比
            label_index_map = {label: idx for idx, label in enumerate(target_labels)}

            # 2. 解析输入数据
            for item in discourse_data.get("classifications", []):
                category_name = item.get("primary_category_name", "")
                current_str = item.get("precent", "0.00%")
                excellent_str = item.get("excellent_course_percent", "0.00%")

                # 处理当前课程百分比
                try:
                    current_value = float(current_str.strip('%'))
                except (ValueError, AttributeError):
                    current_value = 0.0

                # 处理优质课百分比
                try:
                    excellent_value = float(excellent_str.strip('%'))
                except (ValueError, AttributeError):
                    excellent_value = 0.0

                # 更新对应位置数据
                if category_name in label_index_map:
                    idx = label_index_map[category_name]
                    current_values[idx] = current_value
                    excellent_values[idx] = excellent_value

            # 3. 数据验证
            if sum(current_values) == 0 and sum(excellent_values) == 0:
                self.document.add_paragraph("⚠️ 无有效话语形式分析数据可展示")
                return

            # 4. 配置图表样式（字体统一放大，默认字体从10->12）
            plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']
            plt.rcParams['axes.unicode_minus'] = False
            plt.rcParams['font.size'] = 12  # 全局默认字体放大（原无此配置，新增）
            x = np.arange(len(target_labels))  # 标签位置
            width = 0.4  # 柱状图宽度

            # 5. 创建图表（核心：缩小图表尺寸，从(10,6)→(8,5)，适配A4宽度）
            fig, ax1 = plt.subplots(figsize=(8, 5))  # 关键改动：缩小画布尺寸

            # 绘制柱状图（当前课程占比）
            bars = ax1.bar(
                x - width / 2,
                current_values,
                width,
                label='当前课程占比',
                color='#4ECDC4',
                edgecolor='black'
            )

            # 添加数据标签（字体从9→11，更清晰）
            for bar in bars:
                height = bar.get_height()
                ax1.annotate(
                    f'{height:.1f}%',
                    xy=(bar.get_x() + bar.get_width() / 2, height),
                    xytext=(0, 3),  # 3 points vertical offset
                    textcoords="offset points",
                    ha='center', va='bottom',
                    fontsize=11, fontweight='bold'  # 关键改动：数据标签字体放大
                )

            # 创建第二个y轴，用于绘制折线图（优质课指标）
            ax2 = ax1.twinx()
            ax2.plot(
                x,
                excellent_values,
                color='#FF6B6B',
                marker='o',
                linestyle='--',
                linewidth=2.5,  # 线条加粗，配合字体放大
                markersize=9,  # 标记点放大
                label='优质课指标'
            )

            # 为折线图添加数据标签（字体从9→11）
            for i, v in enumerate(excellent_values):
                ax2.annotate(
                    f'{v:.1f}%',
                    xy=(i, v),
                    xytext=(0, 5),  # 5 points vertical offset
                    textcoords="offset points",
                    ha='center', va='bottom',
                    fontsize=11, fontweight='bold',  # 关键改动：数据标签字体放大
                    color='#FF6B6B'
                )

            # 6. 配置坐标轴和图例（字体均放大1-2号）
            ax1.set_xlabel('话语形式', fontsize=14)  # 关键改动：x轴标签从12→14
            ax1.set_ylabel('当前课程占比（%）', fontsize=14, color='#4ECDC4')  # 关键改动：从12→14
            ax2.set_ylabel('优质课指标（%）', fontsize=14, color='#FF6B6B')  # 关键改动：从12→14
            ax1.set_xticks(x)
            ax1.set_xticklabels(target_labels, fontsize=12, rotation=15)  # 关键改动：从10→12
            # 坐标轴刻度字体放大（原默认10，现在继承全局12，无需额外设置）

            # 合并图例（字体从10→12）
            lines1, labels1 = ax1.get_legend_handles_labels()
            lines2, labels2 = ax2.get_legend_handles_labels()
            ax1.legend(
                lines1 + lines2,
                labels1 + labels2,
                loc='upper left',
                fontsize=12,  # 关键改动：图例字体从10→12
                frameon=True,  # 新增：添加图例边框，更清晰
                shadow=True  # 新增：图例阴影，增强层次感
            )

            # 设置标题（字体从14→16，更醒目）
            ax1.set_title(
                title,
                fontsize=16,  # 关键改动：标题字体从14→16
                fontweight='bold',
                pad=20
            )

            # 调整y轴范围，留出空间显示标签（保持逻辑不变）
            max_value = max(max(current_values), max(excellent_values)) if (current_values or excellent_values) else 100
            ax1.set_ylim(0, max_value * 1.2)
            ax2.set_ylim(0, max_value * 1.2)

            # 7. 保存图表（保持高清晰度，优化边距）
            plt.tight_layout()  # 自动调整布局，避免元素重叠
            temp_path = self._create_temp_image()
            # 保存时添加bbox_inches='tight'，确保所有元素都在图内
            plt.savefig(
                temp_path,
                bbox_inches='tight',
                dpi=150,  # 保持清晰度不变
                facecolor='white',
                edgecolor='none'  # 去除边框，更干净
            )
            plt.close()

            # 8. 添加到文档（缩小图片宽度，从7英寸→6.5英寸，适配A4）
            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)
            # 关键改动：图片宽度从7→6.5英寸（A4宽度约8.27英寸，留足边距）
            self.document.add_picture(temp_path, width=Inches(6.5))

        def add_teacher_emotion_chart(self, emotion_data, title="教师情绪水平变化折线图"):
            """
            绘制教师情绪水平折线图，展示积极、中性、消极三种情绪随时间的变化

            参数说明：
            - emotion_data: 教师每分钟情绪数据，格式为列表，元素为"1"(消极)、"2"(中性)、"3"(积极)
            - title: 图表标题
            """
            # 1. 数据验证与转换
            if not isinstance(emotion_data, list) or len(emotion_data) == 0:
                self.document.add_paragraph("⚠️ 无有效教师情绪数据可展示")
                return

            # 转换情绪代码为数值（1=消极，2=中性，3=积极）
            try:
                emotion_values = [int(val) for val in emotion_data]
            except ValueError:
                self.document.add_paragraph("⚠️ 情绪数据格式错误，无法解析")
                return

            # 2. 准备时间轴数据
            time_points = list(range(1, len(emotion_values) + 1))  # 第1分钟到第n分钟

            # 3. 配置情绪类别映射（数值→文字→颜色）
            emotion_mapping = {
                1: {"label": "消极", "color": "#e74c3c"},  # 红色
                2: {"label": "中性", "color": "#f39c12"},  # 橙色
                3: {"label": "积极", "color": "#2ecc71"}  # 绿色
            }

            # 4. 配置图表样式
            plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']  # 解决中文显示
            plt.rcParams['axes.unicode_minus'] = False
            fig, ax = plt.subplots(figsize=(10, 6))

            # 5. 绘制折线图（主趋势线）
            ax.plot(
                time_points,
                emotion_values,
                color="#34495e",  # 深灰色主线
                linestyle="-",
                linewidth=2,
                marker="o",  # 标记点
                markersize=6,
                markerfacecolor="#3498db",  # 标记点填充色
                markeredgewidth=1.5
            )

            # 6. 为每个时间点添加颜色标记（根据情绪类别着色）
            for i, (time, val) in enumerate(zip(time_points, emotion_values)):
                emotion_info = emotion_mapping.get(val, emotion_mapping[2])  # 默认为中性
                ax.scatter(
                    time,
                    val,
                    color=emotion_info["color"],
                    s=80,  # 点大小
                    zorder=3  # 置于主线之上
                )

                # 添加情绪标签（显示文字类别）
                ax.annotate(
                    emotion_info["label"],
                    xy=(time, val),
                    xytext=(0, 10),  # 向上偏移10像素
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    fontsize=9,
                    fontweight="bold",
                    bbox=dict(
                        boxstyle="round,pad=0.3",
                        fc=emotion_info["color"],
                        ec="white",
                        alpha=0.7,
                        color=emotion_info["color"]
                    ),
                    color="white"
                )

            # 7. 配置坐标轴
            ax.set_xlabel("时间（分钟）", fontsize=12, fontweight="bold")
            ax.set_ylabel("情绪水平", fontsize=12, fontweight="bold")

            # 设置Y轴刻度为固定的三个情绪等级
            ax.set_yticks([1, 2, 3])
            ax.set_yticklabels(["消极", "中性", "积极"], fontsize=10)

            # 设置X轴刻度为时间点
            ax.set_xticks(time_points)
            ax.set_xticklabels([f"{t}" for t in time_points], fontsize=10)

            # 添加网格线
            ax.grid(axis="y", linestyle="--", alpha=0.5)

            # 设置标题
            ax.set_title(title, fontsize=14, fontweight="bold", pad=20)

            # 8. 保存图表并添加到文档
            plt.tight_layout()
            temp_path = self._create_temp_image()
            plt.savefig(temp_path, bbox_inches="tight", dpi=150, facecolor="white")
            plt.close()

            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)
            self.document.add_picture(temp_path, width=Inches(7))

        # 柱形图+折线图2
        def add_secondary_indicators_chart(self, discourse_data, title="二级指标与优质课对比分析"):
            """
            生成二级指标对比图表：柱状图显示当前课程占比，折线图显示优质课指标
            """
            # 1. 定义目标二级指标标签顺序
            target_labels = [
                "面向群体", "面向个体", "群体回答", "个体回答",
                "复述", "深化", "扩展", "评价",
                "发布指令", "学习指引"
            ]
            current_values = [0.0] * len(target_labels)  # 当前课程百分比
            excellent_values = [0.0] * len(target_labels)  # 优质课百分比
            label_index_map = {label: idx for idx, label in enumerate(target_labels)}

            # 2. 解析输入数据中的二级分类
            for primary in discourse_data.get("classifications", []):
                for secondary in primary.get("secondary_classifications", []):
                    category_name = secondary.get("secondary_category_name", "")
                    current_str = secondary.get("precent", "0.00%")
                    excellent_str = secondary.get("excellent_course_percent", "0.00%")

                    # 处理当前课程百分比
                    try:
                        current_value = float(current_str.strip('%'))
                    except (ValueError, AttributeError):
                        current_value = 0.0

                    # 处理优质课百分比
                    try:
                        excellent_value = float(excellent_str.strip('%'))
                    except (ValueError, AttributeError):
                        excellent_value = 0.0

                    # 更新对应位置数据
                    if category_name in label_index_map:
                        idx = label_index_map[category_name]
                        current_values[idx] = current_value
                        excellent_values[idx] = excellent_value

            # 3. 数据验证
            if sum(current_values) == 0 and sum(excellent_values) == 0:
                self.document.add_paragraph("⚠️ 无有效二级指标分析数据可展示")
                return

            # 4. 配置图表样式
            plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']
            plt.rcParams['axes.unicode_minus'] = False
            x = np.arange(len(target_labels))  # 标签位置
            width = 0.4  # 柱状图宽度保持不变（避免过窄影响可读性）

            # 5. 核心调整：缩小画布尺寸（从12x7→9x5.5，适配A4横向）
            fig, ax1 = plt.subplots(figsize=(9, 5.5))

            # 绘制柱状图（当前课程占比）
            bars = ax1.bar(
                x - width / 2,
                current_values,
                width,
                label='当前课程占比',
                color='#45B7D1',
                edgecolor='black'
            )

            # 为柱状图添加数据标签（缩小字体，避免拥挤）
            for bar in bars:
                height = bar.get_height()
                if height > 0:  # 只显示有值的标签
                    ax1.annotate(
                        f'{height:.1f}%',
                        xy=(bar.get_x() + bar.get_width() / 2, height),
                        xytext=(0, 2),  # 减小标签与柱顶距离
                        textcoords="offset points",
                        ha='center', va='bottom',
                        fontsize=7,  # 原8→7号
                        fontweight='bold'
                    )

            # 创建第二个y轴，用于绘制折线图（优质课指标）
            ax2 = ax1.twinx()
            line, = ax2.plot(
                x,
                excellent_values,
                color='#FF6B6B',
                marker='o',
                linestyle='--',
                linewidth=1.5,  # 原2→1.5号，细线更适配小画布
                markersize=5,  # 原7→5号，缩小标记点
                label='优质课指标'
            )

            # 为折线图添加数据标签（缩小字体）
            for i, v in enumerate(excellent_values):
                if v > 0:  # 只显示有值的标签
                    ax2.annotate(
                        f'{v:.1f}%',
                        xy=(i, v),
                        xytext=(0, 4),  # 减小标签与点距离
                        textcoords="offset points",
                        ha='center', va='bottom',
                        fontsize=7,  # 原8→7号
                        fontweight='bold',
                        color='#FF6B6B'
                    )

            # 6. 优化坐标轴和图例（关键：解决标签拥挤问题）
            ax1.set_xlabel('二级指标', fontsize=10)  # 原12→10号
            ax1.set_ylabel('当前课程占比（%）', fontsize=10, color='#45B7D1')  # 原12→10号
            ax2.set_ylabel('优质课指标（%）', fontsize=10, color='#FF6B6B')  # 原12→10号
            ax1.set_xticks(x)
            # 纵轴标签旋转60度+缩小字体，避免重叠（原45度→60度，9号→8号）
            ax1.set_xticklabels(target_labels, fontsize=8, rotation=60, ha='right')

            # 合并图例（缩小字体，调整位置）
            lines1, labels1 = ax1.get_legend_handles_labels()
            lines2, labels2 = ax2.get_legend_handles_labels()
            ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper right', fontsize=9)  # 原10→9号

            # 设置标题（缩小字体，减少边距）
            ax1.set_title(title, fontsize=12, fontweight='bold', pad=15)  # 原14→12号，pad20→15

            # 调整y轴范围，留出空间显示标签（保持逻辑不变）
            max_value = max(max(current_values), max(excellent_values)) if (
                    max(current_values) or max(excellent_values)) else 10
            ax1.set_ylim(0, max_value * 1.3)
            ax2.set_ylim(0, max_value * 1.3)

            # 弱化网格线，避免视觉杂乱
            ax1.grid(axis='y', linestyle='--', alpha=0.5)  # 原0.7→0.5

            # 7. 保存图表
            plt.tight_layout()  # 自动压缩元素间距，避免溢出
            temp_path = self._create_temp_image()
            plt.savefig(temp_path, bbox_inches='tight', dpi=150, facecolor='white')
            plt.close()

            # 8. 缩小插入文档的宽度（从8→6.5英寸，确保适配A4）
            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)
            self.document.add_picture(temp_path, width=Inches(6.5))

        # 新增：三角雷达图函数
        def add_triangular_radar_chart(self, labels, data, title="三角雷达图", legend_name=None):
            """
            添加多层浅色三角形底纹、外部数据指向的三角雷达图，适配A4一半宽度

            :param labels: 三个顶点的标签列表（长度必须为3）
            :param data: 数据值列表（长度必须为3）
            :param title: 图表标题
            :param legend_name: 图例名称（可选）
            """
            if len(labels) != 3 or len(data) != 3:
                print("❌ 三角雷达图需要 exactly 3 个标签和 3 个数据值")
                return

            # A4一半宽度（约10厘米）
            a4_half_width = 3
            fig, ax = plt.subplots(figsize=(a4_half_width, a4_half_width), subplot_kw=dict(polar=True))

            # 计算三角形角度（等边分布）
            angles = np.linspace(0, 2 * np.pi, 3, endpoint=False).tolist()
            values = data + [data[0]]
            angles = angles + [angles[0]]
            labels = labels + [labels[0]]

            # 绘制多层浅色三角形底纹
            max_value = max(data) if max(data) > 0 else 1
            layer_count = 5  # 层数可调整
            for i in range(1, layer_count + 1):
                layer_values = [max_value * (i / layer_count) for _ in range(3)] + [max_value * (i / layer_count)]
                ax.plot(angles, layer_values, 'lightgray', linestyle='-', alpha=0.5, linewidth=1)

            # 绘制数据三角形
            ax.fill(angles, values, 'blue', alpha=0.5)
            ax.plot(angles, values, 'blue', linewidth=2)

            # 隐藏极坐标默认元素
            ax.grid(False)
            ax.spines['polar'].set_visible(False)
            ax.set_yticks([])

            # 设置顶点标签
            ax.set_thetagrids(np.degrees(angles[:3]), labels[:3], fontsize=10)

            # 添加数值指向标签
            for i in range(3):
                label_angle = angles[i]
                label_radius = values[i] * 1.1  # 数值标签在三角形外
                ax.text(
                    label_angle, label_radius,
                    f'{values[i]}',
                    ha='center', va='center',
                    fontsize=9, fontweight='bold',
                    color='black'
                )

            # 添加标题
            plt.title(title, fontsize=12, pad=10)

            # 图例设置
            if legend_name:
                ax.legend([legend_name], loc='upper right', bbox_to_anchor=(1.2, 1.1), fontsize=9)

            # 保存并添加到文档
            temp_path = self._create_temp_image()
            plt.tight_layout()
            plt.savefig(temp_path, bbox_inches='tight', dpi=150)
            plt.close()

            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)

            img_para = self.document.add_paragraph()
            img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            img_run = img_para.add_run()
            img_run.add_picture(temp_path, width=Inches(a4_half_width))

        def add_student_emotion_chart(self, emotion_data, title="学生情绪分布分析"):
            """
            生成学生情绪分布组合图表：
            - 左侧：情绪分布饼图（积极、中性、消极）
            - 右侧：横向线型图展示各情绪比例（修复颜色参数错误）
            """
            # 1. 数据解析与汇总
            try:
                total_negative = 0
                total_neutral = 0
                total_positive = 0

                for time_key in emotion_data:
                    time_data = emotion_data[time_key]
                    if isinstance(time_data, list) and len(time_data) > 0:
                        emotions = time_data[0]
                        total_negative += emotions.get("negative", 0)
                        total_neutral += emotions.get("neutral", 0)
                        total_positive += emotions.get("positive", 0)

                total = total_negative + total_neutral + total_positive
                if total == 0:
                    self.document.add_paragraph("⚠️ 无有效学生情绪数据可展示")
                    return

                neg_ratio = total_negative / total * 100
                neu_ratio = total_neutral / total * 100
                pos_ratio = total_positive / total * 100

            except (TypeError, KeyError) as e:
                self.document.add_paragraph(f"⚠️ 学生情绪数据解析失败: {str(e)}")
                return

            # 2. 配置样式与中文显示
            plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']
            plt.rcParams['axes.unicode_minus'] = False

            # 3. 创建组合图表
            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 6))
            fig.suptitle(title, fontsize=16, fontweight='bold', y=1.05)

            # 情绪类别配置（修复颜色参数错误的核心）
            labels = ["积极", "中性", "消极"]
            colors = ["#2ecc71", "#f39c12", "#e74c3c"]  # 颜色列表
            values = [total_positive, total_neutral, total_negative]
            ratios = [pos_ratio, neu_ratio, neg_ratio]

            # 4. 左侧：绘制饼图
            wedges, texts, autotexts = ax1.pie(
                values,
                labels=labels,
                colors=colors,  # 饼图支持颜色列表
                autopct=lambda p: f'{p:.1f}%\n({int(p * total / 100)})',
                startangle=90,
                textprops={'fontsize': 11},
                wedgeprops={'edgecolor': 'white', 'linewidth': 2}
            )

            for text in texts:
                text.set_fontweight('bold')
            for autotext in autotexts:
                autotext.set_color('white')
                autotext.set_fontweight('bold')
                autotext.set_fontsize(10)

            ax1.axis('equal')
            ax1.set_title("情绪分布占比", fontsize=12, fontweight='bold', pad=10)

            # 5. 右侧：绘制横向线型图（修复颜色参数传递方式）
            y_pos = np.arange(len(labels))

            # 为每个数据点单独绘制线条和标记（解决颜色列表问题）
            for i in range(len(labels)):
                # 绘制横向线条
                ax2.hlines(
                    y=y_pos[i],
                    xmin=0,
                    xmax=ratios[i],
                    color=colors[i],  # 传递单个颜色值而非列表
                    linewidth=5,
                    alpha=0.7
                )

                # 添加标记点
                ax2.plot(
                    ratios[i],
                    y_pos[i],
                    'o',
                    color=colors[i],  # 传递单个颜色值而非列表
                    markersize=10,
                    markeredgecolor='white',
                    markeredgewidth=2
                )

            # 添加数值标签
            for i, ratio in enumerate(ratios):
                ax2.annotate(
                    f'{ratio:.1f}%',
                    xy=(ratio + 1, i),
                    xytext=(0, 0),
                    textcoords="offset points",
                    ha='left',
                    va='center',
                    fontsize=11,
                    fontweight='bold',
                    color=colors[i]
                )

            # 配置右侧图表
            ax2.set_yticks(y_pos)
            ax2.set_yticklabels(labels, fontsize=11, fontweight='bold')
            ax2.set_xlabel('占比 (%)', fontsize=12, fontweight='bold')
            ax2.set_xlim(0, max(ratios) + 10)
            ax2.set_title("情绪比例对比", fontsize=12, fontweight='bold', pad=10)
            ax2.grid(axis='x', linestyle='--', alpha=0.5)

            # 6. 调整布局并保存
            plt.tight_layout()
            temp_path = self._create_temp_image()
            plt.savefig(temp_path, bbox_inches='tight', dpi=150, facecolor='white')
            plt.close()

            # 7. 添加到文档
            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)
            self.document.add_picture(temp_path, width=Inches(8))

        def add_student_focus_area_chart(self, focus_data, title="学生课堂专注度变化折线面积图"):
            """
            绘制学生课堂专注度折线面积图，展示不同时间点的抬头人数变化

            参数说明：
            - focus_data: 学生专注度数据，格式为字典，键为时间点（"1"到"n"），值为抬头人数
            - title: 图表标题
            """
            # 1. 数据解析与排序
            try:
                # 将时间点转换为整数并排序
                time_points = sorted([int(key) for key in focus_data.keys()])
                # 按排序后的时间点提取对应人数
                focus_values = [focus_data[str(t)] for t in time_points]

                # 数据验证
                if not focus_values or len(focus_values) != len(time_points):
                    self.document.add_paragraph("⚠️ 无有效学生专注度数据可展示")
                    return

            except (TypeError, ValueError, KeyError) as e:
                self.document.add_paragraph(f"⚠️ 学生专注度数据解析失败: {str(e)}")
                return

            # 2. 配置样式与中文显示
            plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']
            plt.rcParams['axes.unicode_minus'] = False

            # 3. 创建图表
            fig, ax = plt.subplots(figsize=(10, 6))

            # 4. 绘制折线面积图
            # 绘制填充区域（面积部分）
            ax.fill_between(
                time_points,
                focus_values,
                color="#3498db",
                alpha=0.3,  # 透明度
                label="专注度分布"
            )

            # 绘制折线（边界线）
            ax.plot(
                time_points,
                focus_values,
                color="#3498db",
                linewidth=2.5,
                marker="o",  # 标记点
                markersize=7,
                markerfacecolor="#2980b9",
                markeredgewidth=2,
                markeredgecolor="white"
            )

            # 5. 添加数据标签（显示具体人数）
            for t, val in zip(time_points, focus_values):
                ax.annotate(
                    f"{val}人",
                    xy=(t, val),
                    xytext=(0, 10),  # 向上偏移10像素
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    fontsize=9,
                    fontweight="bold",
                    bbox=dict(
                        boxstyle="round,pad=0.3",
                        fc="white",
                        ec="#3498db",
                        alpha=0.8
                    )
                )

            # 6. 配置坐标轴
            ax.set_xlabel("时间（分钟）", fontsize=12, fontweight="bold")
            ax.set_ylabel("抬头人数（专注人数）", fontsize=12, fontweight="bold")

            # 设置X轴刻度
            ax.set_xticks(time_points)
            ax.set_xticklabels([f"{t}" for t in time_points], fontsize=10)

            # 设置Y轴范围（从0开始，留10%余量）
            max_val = max(focus_values) if focus_values else 0
            ax.set_ylim(0, max_val * 1.1)

            # 添加网格线
            ax.grid(axis="y", linestyle="--", alpha=0.5)

            # 添加图例
            ax.legend(loc="upper right", fontsize=10)

            # 设置标题
            ax.set_title(title, fontsize=14, fontweight="bold", pad=20)

            # 7. 调整布局并保存
            plt.tight_layout()
            temp_path = self._create_temp_image()
            plt.savefig(temp_path, bbox_inches="tight", dpi=150, facecolor="white")
            plt.close()

            # 8. 添加到文档
            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)
            self.document.add_picture(temp_path, width=Inches(7))

        # 第一章：课程基础信息
        def add_chapter1_content(self, video_info):
            self.add_chapter(1, "课程基础信息")

            info = video_info.get("video_basic_info", {})

            needed_keys = ["courseName", "school", "educationStage", "grade", "teachingAge", "title", "teachingTime",
                           "teacherName", "region", "courseType", "className", "teacherAge", "teacherTitle",
                           "courseScore"]
            # 只保留指定键的内容（过滤掉其他键）
            filtered_info = {key: info[key] for key in needed_keys if key in info}

            items = list(filtered_info.items())

            num_rows = (len(items) + 1) // 2

            table = self.document.add_table(rows=num_rows, cols=2)
            # table.style = 'Table Grid'  # 显示网格线
            table.autofit = True  # 自动适配内容
            for col in table.columns:
                col.width = Cm(8)

            for i in range(num_rows):
                if i < len(items):
                    key, value = items[i]
                    self._set_cell_text(table.cell(i, 0), key, value)
                j = i + num_rows
                if j < len(items):
                    key, value = items[j]
                    self._set_cell_text(table.cell(i, 1), key, value)

        # 设置表格单元格文本
        def _set_cell_text(self, cell, key, value):
            formatted_key = self._format_key(key)
            para = cell.paragraphs[0]
            para.paragraph_format.space_after = Pt(0)  # 取消段后间距
            para.paragraph_format.word_wrap = True  # 自动换行

            # 键：加粗 + 10pt
            run_key = para.add_run(f"{formatted_key}：")
            run_key.font.bold = True
            run_key.font.size = Pt(10)  # 原9pt → 10pt
            run_key.font.name = 'SimHei'
            run_key.element.rPr.rFonts.set(qn('w:eastAsia'), 'SimHei')

            # 值：10pt + 超长文本自动换行
            run_val = para.add_run(str(value))
            run_val.font.size = Pt(10)
            run_val.font.name = 'SimHei'
            run_val.element.rPr.rFonts.set(qn('w:eastAsia'), 'SimHei')

        def _format_key(self, key):
            """将英文key转换为中文"""
            key_mapping = {
                "courseName": "课程名称",
                "school": "学校",
                "educationStage": "教育阶段",
                "grade": "年级",
                "teachingAge": "教龄（年）",
                "title": "教师职称",
                "teachingTime": "授课时间",
                "teacherName": "教师姓名",
                "region": "地区",
                "courseType": "课程类型",
                "className": "授课班级",
                "teacherAge": "教师年龄",
                "teacherTitle": "教师头衔",
                "courseScore": "课程评分"
            }
            return key_mapping.get(key, key)

        def add_discourse_wordclouds(self, other_discourse_data):
            """生成三个词云图：关键词、违规语、口头语（修复中文显示）"""
            # 解析数据
            try:
                if isinstance(other_discourse_data, str):
                    cleaned_data = re.sub(r'\n\s*', '', other_discourse_data)
                    other_discourse_data = json.loads(cleaned_data)

                analysis_data = other_discourse_data.get("other_discourse_analysis", {})
                keywords = analysis_data.get("keywords", {})
                forbidden = analysis_data.get("forbidden", [])
                orals = analysis_data.get("orals", {})

                forbidden_dict = {word: 1 for word in forbidden} if forbidden else {}

            except (json.JSONDecodeError, TypeError) as e:
                self.document.add_paragraph(f"⚠️ 话语数据解析失败: {str(e)}")
                return

            # 生成关键词词云
            # self.document.add_paragraph("关键词词云图")
            self.document.add_heading("关键词词云图", level=3)
            keywords_fig = generate_wordcloud(keywords, "课堂关键词分布")
            temp_path = self._create_temp_image()
            keywords_fig.savefig(temp_path, bbox_inches='tight', dpi=150)
            plt.close(keywords_fig)
            # 优化2：图像居中 + 强制最大宽度
            img_para = self.document.add_paragraph()
            img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER  # 居中
            img_run = img_para.add_run()
            img_run.add_picture(temp_path, width=self.MAX_IMG_WIDTH)  # 约束宽度

            # 生成口头语词云
            # self.document.add_paragraph("口头语词云图")
            self.document.add_heading("口头语词云图", level=3)
            orals_fig = generate_wordcloud(orals, "课堂口头语分布")
            temp_path = self._create_temp_image()
            orals_fig.savefig(temp_path, bbox_inches='tight', dpi=150)
            plt.close(orals_fig)
            # 优化2：图像居中 + 强制最大宽度
            img_para = self.document.add_paragraph()
            img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER  # 居中
            img_run = img_para.add_run()
            img_run.add_picture(temp_path, width=self.MAX_IMG_WIDTH)  # 约束宽度

            # 生成违规语词云
            # self.document.add_paragraph("违规语词云图")
            self.document.add_heading("违规语词云图", level=3)
            forbidden_fig = generate_wordcloud(forbidden_dict, "课堂违规语分布")
            temp_path = self._create_temp_image()
            forbidden_fig.savefig(temp_path, bbox_inches='tight', dpi=150)
            plt.close(forbidden_fig)
            # 优化2：图像居中 + 强制最大宽度
            img_para = self.document.add_paragraph()
            img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER  # 居中
            img_run = img_para.add_run()
            img_run.add_picture(temp_path, width=self.MAX_IMG_WIDTH)  # 约束宽度

        # 第2-7章内容
        def add_chapter2_content(self):
            self.add_chapter(2, "教学内容")
            teaching_content_summary = json_load['teaching_content_summary']['response']
            self.add_text_content(teaching_content_summary)

        def add_chapter3_content(self):
            self.add_chapter(3, "教学评分与综合评价")

            # 新增：添加三角雷达图示例（学生参与度分析）
            a = json_load['teaching_rating']["师生情绪得分"]
            b = json_load['teaching_rating']["师生行为得分"]
            c = json_load['teaching_rating']["教学话语得分"]
            d = json_load['teaching_rating']["课堂综合评分"]
            e = json_load["comprehensive_review"]["response"]
            self.add_triangular_radar_chart(
                labels=["师生情绪", "师生行为", "教学话语"],
                data=[a, b, c],
                title="学生综合表现雷达图"
            )
            self.add_text_content(f"师生情绪得分：{a}\n师生行为得分：{b}\n教学话语得分：{c}\n课堂综合评分：{d}")
            self.add_text_content(e)

        def add_chapter4_content(self):
            self.add_chapter(4, "师生行为分析")
            self.document.add_heading("4.1 教师情绪", level=2)

            a = json_load["teach_stu_emo_behavior"]["data"]["teacher_behavior_ratio"]["guide"]  # 指导
            b = json_load["teach_stu_emo_behavior"]["data"]["teacher_behavior_ratio"]["inspect"]  # 巡视
            c = json_load["teach_stu_emo_behavior"]["data"]["teacher_behavior_ratio"]["teach"]  # 讲解

            # 饼图
            a = float(a.strip('%'))
            b = float(b.strip('%'))
            c = float(c.strip('%'))
            report.add_pie_chart(
                labels=[f"个别指导:{a}", f"教师巡视:{b}", f"全班讲解:{c}"],
                sizes=[a, b, c],
                title="该节课教师行为"
            )

            # 柱状图
            categories = ['全班讲解', '个别指导', '教师巡视']
            self.add_bar_chart(
                categories=categories,
                values1=[c, a, b],
                values2=[49, 28, 30],  # 优质课
                label1="该节课",
                label2="优质课",
                title="各班科目成绩对比"
            )

            # 时序图
            sample_stu_action_list = json_load['CV_Recognise_content']["result"]['data']["teaActionList"]

            # 2. （可选）自定义行为类型映射（覆盖默认值）
            custom_mapping = {
                1: {"name": "师生互动", "color": "#ff6b6b"},
                2: {"name": "指导学生", "color": "#ff6b6b"},
                3: {"name": "巡视", "color": "#ff6b6b"},
                4: {"name": "板书", "color": "#ff6b6b"},
                5: {"name": "讲授", "color": "#4ecdc4"},
                6: {"name": "静默", "color": "#45b7d1"}
            }

            # 3. 调用函数生成图表（假设 doc_gen 是文档生成器实例）
            self.add_student_action_timeline(
                stu_action_list=sample_stu_action_list,
                action_mapping=custom_mapping,  # 若用默认映射，可省略此参数
                title="教师课堂行为时序分析",
                ylabel="教师行为类别"
            )

            # self.add_text_content("4.2 学生行为")
            self.document.add_heading("4.2 学生行为", level=2)

            a = json_load["teach_stu_emo_behavior"]["data"]["student_behavior_ratio"]["activity"]  # 小组活动
            b = json_load["teach_stu_emo_behavior"]["data"]["student_behavior_ratio"]["display"]  # 汇报显示
            c = json_load["teach_stu_emo_behavior"]["data"]["student_behavior_ratio"]["listen"]  # 学生听讲
            d = json_load["teach_stu_emo_behavior"]["data"]["student_behavior_ratio"]["reply"]  # 学生回答
            e = json_load["teach_stu_emo_behavior"]["data"]["student_behavior_ratio"]["seatwork"]  # 学生做题

            # 饼图
            a = float(a.strip('%'))
            b = float(b.strip('%'))
            c = float(c.strip('%'))
            d = float(d.strip('%'))
            e = float(e.strip('%'))
            report.add_pie_chart(
                labels=[f"小组活动:{a}", f"汇报显示:{b}", f"学生听讲:{c}", f"学生回答:{d}", f"学生做题:{e}"],
                sizes=[a, b, c, d, e],
                title="该节课学生行为"
            )

            # 柱状图
            categories = ['小组活动', '汇报显示', '学生听讲', '学生回答', '学生做题']
            self.add_bar_chart(
                categories=categories,
                values1=[a, b, c, d, e],
                values2=[30, 36, 15, 33, 14],  # 优质课
                label1="该节课",
                label2="优质课",
                title="各班科目成绩对比"
            )

            # 时序图
            sample_stu_action_list = json_load['CV_Recognise_content']["result"]['data']["stuActionList"]

            # 2. （可选）自定义行为类型映射（覆盖默认值）
            custom_mapping = {
                8: {"name": "学生回答", "color": "#ff6b6b"},
                9: {"name": "小组活动", "color": "#ff6b6b"},
                10: {"name": "汇报显示", "color": "#ff6b6b"},
                11: {"name": "学生做题", "color": "#4ecdc4"},
                12: {"name": "学生听讲", "color": "#45b7d1"},
                7: {"name": "学生朗读", "color": "#ff6b6b"}
            }

            # 3. 调用函数生成图表（假设 doc_gen 是文档生成器实例）
            self.add_student_action_timeline(
                stu_action_list=sample_stu_action_list,
                action_mapping=custom_mapping,  # 若用默认映射，可省略此参数
                title="学生课堂行为时序分析",
                ylabel="学生行为类别"
            )

            # self.add_text_content("4.3 其他教学行为")
            self.document.add_heading("4.3 其他教学行为", level=2)

            # 点状分布图
            patrol_list = json_load["CV_Recognise_content"]["result"]["data"]["patrolList"]
            self.add_scatter_plot(
                patrol_list=patrol_list,
                title="教室人员分布与区域划分图"
            )

            # 注意力分布图add_teacher_attention_chart
            attention_data = json_load["CV_Recognise_content"]["result"]["data"]["tea_attention"]

            # 调用方式
            self.add_teacher_attention_rect_chart(
                attention_data=attention_data,
                title="教师课堂注意力方向分布"
            )

            a = json_load["teach_stu_emo_behavior"]["data"]["behavior_conclusion"]
            self.add_text_content(a)

        def add_chapter5_content(self):
            self.add_chapter(5, "教学话语分析")
            self.document.add_heading("5.1 话语形式分析", level=2)

            # 假设原始数据存储在变量raw_data中
            raw_data = json_load["speaking_analyze"]["result"]

            discourse_form_data = raw_data["话语形式分析结果"]["discourse_form"]
            # 饼图
            self.add_discourse_form_pie(
                discourse_data=discourse_form_data,
                title="课堂话语形式占比分析"
            )
            target_labels = ["反馈", "管理", "陈述", "提问", "回答"]
            discourse_form_data = raw_data["话语形式分析结果"]["discourse_form"]
            # 柱形图+折线图1
            self.add_discourse_combined_chart(
                target_labels=target_labels,
                discourse_data=discourse_form_data,
                title="话语形式占比与优质课指标对比分析"
            )

            discourse_form_data = raw_data["话语形式分析结果"]["discourse_form"]
            # 柱形图+折线图2
            self.add_secondary_indicators_chart(
                discourse_data=discourse_form_data,
                title="二级指标与优质课基准对比分析"
            )
            a = json_load["speaking_analyze"]["result"]["话语形式分析结果"]["discourse_form"]
            cleaned_summary = clean_text(a["summary"])
            self.add_text_content(cleaned_summary)

            self.document.add_heading("5.2 话语功能分析", level=2)
            raw_data = json_load["speaking_analyze"]["result"]

            discourse_function_data = raw_data["话语功能分析结果"]["discourse_form"]
            # 生成饼图
            self.add_discourse_function_pie(
                discourse_data=discourse_function_data,
                title="话语功能一级指标占比分布"
            )

            # 生成一级指标对比图
            self.add_discourse_function_primary_chart(
                discourse_data=discourse_function_data,
                title="话语功能一级指标与优质课基准对比"
            )
            # 2. 调用函数生成图表（假设 doc_gen 是文档生成器实例）
            self.add_discourse_function_chart(
                discourse_data=discourse_function_data,
                title="话语功能二级指标与优质课基准对比"
            )
            a = json_load["speaking_analyze"]["result"]["话语功能分析结果"]["discourse_form"]["summary"]
            self.add_text_content(a)

            self.document.add_heading("5.3 其他话语分析", level=2)
            raw_data = json_load["speaking_analyze"]["result"]

            # 1. 提取语速数据（注意：原始数据中是字符串格式，需要先解析）
            other_discourse_str = raw_data["其他话语分析结果"]
            # 2. 调用函数生成语速分布图
            self.add_speech_speed_chart(
                other_discourse_data=other_discourse_str,
                title="课堂语速变化分布图"
            )
            other_discourse_str = raw_data["其他话语分析结果"]
            # 2. 调用函数生成三个词云图
            self.add_discourse_wordclouds(other_discourse_data=other_discourse_str)
            a = json_load["speaking_analyze"]["result"]["其他话语分析结果"]
            cleaned_data = re.sub(r'\n\s*', '', a)
            other_discourse_data = json.loads(cleaned_data)
            analysis_data = other_discourse_data.get("conclusion", {})
            self.add_text_content(analysis_data)

        def add_chapter6_content(self):
            self.add_chapter(6, "师生情绪分析")
            self.document.add_heading("6.1 教师情绪", level=2)

            teacher_emotion_data = json_load["teach_stu_emo_behavior"]["data"]["teacher_emotion_per_minute"]

            self.add_teacher_emotion_chart(
                emotion_data=teacher_emotion_data,
                title="教师课堂情绪变化趋势"
            )

            self.document.add_heading("6.2 学生情绪", level=2)
            student_emotion_data = json_load["CV_Recognise_content"]["result"]["data"]["student_emotions"]
            self.add_student_emotion_chart(
                emotion_data=student_emotion_data,
                title="学生课堂情绪分布分析"
            )

            self.document.add_heading("6.3 课堂专注度", level=2)
            focus_data = json_load["CV_Recognise_content"]["result"]["data"]["stu_raiseHead_num"]
            # 调用函数生成图表
            self.add_student_focus_area_chart(
                focus_data=focus_data,
                title="学生课堂专注度（抬头人数）变化趋势"
            )
            a = json_load["teach_stu_emo_behavior"]["data"]["emotion_conclusion"]
            self.add_text_content(a)

        def add_chapter7_content(self):
            self.add_chapter(7, "教学分析与教学建议")
            self.document.add_heading("7.1 问题分析", level=2)
            a = json_load["question_analyze"]
            self.add_text_content(a)
            self.document.add_heading("7.2 教学建议", level=2)
            b = json_load["improvement_opinion"]
            self.add_text_content(b)

        # 生成完整报告
        def generate_full_report(self, video_info):
            self.add_title()
            self.add_chapter1_content(video_info)
            self.document.add_page_break()

            self.add_chapter2_content()
            self.document.add_page_break()

            self.add_chapter3_content()
            self.document.add_page_break()

            self.add_chapter4_content()
            self.document.add_page_break()

            self.add_chapter5_content()
            self.document.add_page_break()

            self.add_chapter6_content()
            self.document.add_page_break()

            self.add_chapter7_content()

            docx_path = self.save_docx()
            pdf_path = self.convert_to_pdf(docx_path)

            self.clean_temp_files()

            return docx_path, pdf_path

    # 1. 获取前端传递的videoId
    video_id = request.args.get('video_id')
    if not video_id:
        return jsonify({"error": "缺少视频ID参数：video_id"}), 400

    # 2. 构建CSV文件路径（与video_to_txt接口保持一致的命名规则）
    json_filename = f"{video_id}_result.json"
    json_path = os.path.join(r"./整合结果", json_filename)

    # 3. 检查CSV文件是否已存在
    if os.path.exists(json_path):
        print(f"{video_id}对应分析结果文件存在")
        file_path = json_path
    else:
        print(f"json文件不存在（videoId：{video_id}）")


    with open(file_path,'r',encoding='utf8') as f:
        json_load = json.load(f)  # dict

    course_info = {"video_basic_info":json_load['video_basic_info']}
    report = ReportGenerator(title="AI课程分析报告")
    docx_path, pdf_path = report.generate_full_report(course_info)

    print("\n🎉 报告生成流程结束！")
    if docx_path:
        print(f"📄 DOCX文件：{docx_path}")
        return jsonify({"code":200,"report_path":f"{docx_path}"})
    if pdf_path:
        print(f"📄 PDF文件：{pdf_path}")
        return jsonify({"code":200,"report_path":f"{pdf_path}"})




# 评价报告下载
# 配置允许下载的根目录（为了安全，限制只能下载该目录及其子目录下的文件）
import zipfile
from flask import Flask, request, jsonify, send_from_directory
import tempfile  # 用于创建临时ZIP文件

ALLOWED_DOWNLOAD_ROOT = os.path.abspath('./output')  # 可以根据实际情况修改
# 确保允许下载的目录存在
os.makedirs(ALLOWED_DOWNLOAD_ROOT, exist_ok=True)
@app.route('/api/download-file', methods=['GET'])
def download_file():
    # 临时ZIP文件的生命周期管理（自动删除临时文件）
    with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as temp_zip_file:
        temp_zip_path = temp_zip_file.name  # 临时ZIP文件路径

        try:
            # 1. 获取并解析video_id参数（支持单个或多个，逗号分隔）
            video_ids_str = request.args.get('video_id')
            if not video_ids_str:
                return jsonify({"status": "error", "message": "请提供video_id参数"}), 400

            # 分割、去重、过滤空值，处理多video_id
            video_ids = [vid.strip() for vid in video_ids_str.split(',') if vid.strip()]
            if not video_ids:
                return jsonify({"status": "error", "message": "video_id参数不能为空或无效"}), 400

            # 2. 逐个生成报告，收集有效文件路径
            valid_report_paths = []  # 存储所有生成成功的报告路径
            failed_video_ids = []    # 存储生成失败的video_id，用于提示

            for video_id in video_ids:
                try:
                    # 调用报告生成接口
                    resp = requests.get(
                        "http://localhost:5000/api/report",
                        params={"video_id": video_id},
                        timeout=30  # 设置超时时间，避免阻塞
                    )
                    resp.raise_for_status()  # 触发HTTP错误（如404/500）
                    report_path = resp.json()['report_path']

                    # 验证报告文件是否真实存在
                    if os.path.exists(report_path) and os.path.isfile(report_path):
                        valid_report_paths.append((video_id, report_path))
                        print(f"✅ video_id [{video_id}] 报告生成成功：{report_path}")
                    else:
                        raise FileNotFoundError(f"报告文件不存在：{report_path}")

                except Exception as e:
                    failed_video_ids.append({
                        "video_id": video_id,
                        "error": str(e)
                    })
                    print(f"❌ video_id [{video_id}] 报告生成失败：{str(e)}")
                    continue  # 跳过失败的，继续处理下一个

            # 3. 校验是否有有效文件可打包
            if not valid_report_paths:
                return jsonify({
                    "status": "error",
                    "message": "所有video_id均未生成成功报告",
                    "failed_details": failed_video_ids
                }), 400

            # 4. 将有效报告文件打包到临时ZIP
            with zipfile.ZipFile(temp_zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                for video_id, report_path in valid_report_paths:
                    # 获取报告文件名（保留原文件名，便于识别）
                    report_filename = os.path.basename(report_path)
                    # 向ZIP中添加文件，arcname指定ZIP内的文件名
                    zipf.write(report_path, arcname=report_filename)
                    print(f"📦 已添加到ZIP：{report_filename}")

            # 5. 返回ZIP压缩包供下载
            # 生成ZIP文件名（包含所有video_id，用短横线连接）
            zip_filename = f"reports_{'-'.join(video_ids[:5])}{'...' if len(video_ids)>5 else ''}.zip"
            directory, filename = os.path.split(temp_zip_path)

            # 6. 构造响应，返回ZIP文件
            response = send_from_directory(
                directory=directory,
                path=filename,
                as_attachment=True,
                download_name=zip_filename  # 浏览器下载时显示的文件名
            )

            # 7. 附加提示信息（通过响应头传递，不影响文件下载）
            response.headers['X-Success-Count'] = str(len(valid_report_paths))
            response.headers['X-Failed-Count'] = str(len(failed_video_ids))
            if failed_video_ids:
                response.headers['X-Failed-Details'] = str(failed_video_ids)  # 可选：传递失败详情

            print(f"📤 所有有效报告已打包为ZIP：{zip_filename}，共{len(valid_report_paths)}个文件")
            return response

        except Exception as e:
            app.logger.error(f"处理文件打包时出错：{str(e)}", exc_info=True)
            return jsonify({
                "status": "error",
                "message": f"文件打包失败：{str(e)}",
                "failed_video_ids": [f["video_id"] for f in failed_video_ids]
            }), 500

        finally:
            # 清理临时ZIP文件（避免占用磁盘空间）
            def clean_temp_file():
                if os.path.exists(temp_zip_path):
                    try:
                        os.remove(temp_zip_path)
                        print(f"🧹 临时ZIP文件已清理：{temp_zip_path}")
                    except Exception as e:
                        app.logger.warning(f"清理临时文件失败：{str(e)}")
            # 注册清理函数，在响应发送完成后执行
            import atexit
            atexit.register(clean_temp_file)





# 语音转写及编码文件下载接口
from io import BytesIO
from flask import Flask, request, make_response
import Levenshtein
# 配置三个文件的存放目录，可根据实际情况修改
CSV1_DIR = "./csv_results"  # video_id_result.csv存放目录
CSV2_DIR = "./话语形式分析结果"  # 话语形式_分类对话_video_id.csv存放目录
TXT_DIR = "./话语功能分析结果"  # 分类后文本_video_id.txt存放目录


def clean_data(data):
    """清洗数据，去除不可见字符和多余空格"""
    if isinstance(data, str):
        cleaned = re.sub(r'[\x00-\x08\x0b-\x0c\x0e-\x1f]', '', data)
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()
        return cleaned
    return data
def normalize_text(text):
    """标准化文本用于匹配"""
    if not text:
        return ""
    text = re.sub(r'[^\w\s]', '', text)
    text = text.lower()
    text = re.sub(r'\s+', ' ', text).strip()
    return text
def extract_categories(form_str):
    """提取对话内容和形式分类"""
    if not form_str or pd.isna(form_str):
        return "", "", ""

    form_str = clean_data(form_str)
    parts = form_str.rsplit(" - ", 2)
    content = parts[0].strip()

    if ": " in content:
        content = content.split(": ", 1)[1].strip()

    if len(parts) == 3:
        return content, parts[1].strip(), parts[2].strip()
    elif len(parts) == 2:
        return content, parts[1].strip(), ""
    else:
        return content, "", ""
def extract_functions(func_str):
    """提取对话内容和功能分类"""
    if not func_str or pd.isna(func_str):
        return "", "", ""

    func_str = clean_data(func_str)
    parts = func_str.split(" | ", 2)
    content = parts[0].strip()

    if "：" in content:
        content = content.split("：", 1)[1].strip()
    elif ": " in content:
        content = content.split(": ", 1)[1].strip()

    if len(parts) >= 3:
        return content, parts[1].strip(), parts[2].strip()
    elif len(parts) == 2:
        return content, parts[1].strip(), ""
    else:
        return content, "", ""
def find_best_match(target, candidates, threshold=0.7):
    """寻找最匹配的对话内容"""
    target_norm = normalize_text(target)
    best_match = None
    best_score = 0

    for candidate in candidates:
        candidate_norm = normalize_text(candidate["content"])
        score = Levenshtein.ratio(target_norm, candidate_norm)

        if score > best_score and score >= threshold:
            best_score = score
            best_match = candidate
            if score > 0.95:
                return best_match

    return best_match
@app.route('/api/download_merged', methods=['GET'])
def download_merged_file():
    # 获取前端传递的video_id参数（支持单个或多个，逗号分隔）
    video_ids_str = request.args.get('video_id')
    if not video_ids_str:
        return "缺少video_id参数", 400

    # 处理多video_id，分割、去重并过滤空值
    video_ids = [vid.strip() for vid in video_ids_str.split(',') if vid.strip()]
    if not video_ids:
        return "video_id参数不能为空或无效", 400

    try:
        # 创建临时ZIP文件存储所有生成的Excel
        with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as temp_zip_file:
            temp_zip_path = temp_zip_file.name

            # 逐个处理每个video_id
            valid_files = []  # 存储成功生成的文件信息
            failed_ids = []   # 存储处理失败的video_id及原因

            for video_id in video_ids:
                try:
                    # 构建文件路径
                    csv1_path = os.path.join(CSV1_DIR, f"{video_id}_result.csv")
                    csv2_path = os.path.join(CSV2_DIR, f"话语形式_分类对话_{video_id}.csv")
                    txt_path = os.path.join(TXT_DIR, f"分类后文本_{video_id}.txt")

                    # 检查文件存在性
                    missing_files = []
                    for path in [csv1_path, csv2_path, txt_path]:
                        if not os.path.exists(path):
                            missing_files.append(path)
                    if missing_files:
                        raise FileNotFoundError(f"缺失文件: {', '.join(missing_files)}")

                    # 读取并处理第一个CSV
                    df1 = pd.read_csv(csv1_path)
                    df1 = df1.applymap(clean_data)
                    required_columns = ['时间', '角色', '内容']
                    if not all(col in df1.columns for col in required_columns):
                        raise ValueError("第一个CSV文件缺少必要的列")

                    # 处理第二个CSV
                    df2 = pd.read_csv(csv2_path)
                    df2 = df2.applymap(clean_data)
                    if '分类结果' not in df2.columns:
                        raise ValueError("第二个CSV文件缺少'分类结果'列")

                    form_data = []
                    for _, row in df2.iterrows():
                        content, level1, level2 = extract_categories(row['分类结果'])
                        form_data.append({"content": content, "形式一级": level1, "形式二级": level2})

                    # 处理TXT文件
                    func_data = []
                    with open(txt_path, 'r', encoding='utf-8') as f:
                        for line in f.readlines():
                            line = line.strip()
                            if line:
                                content, level1, level2 = extract_functions(line)
                                func_data.append({"content": content, "功能一级": level1, "功能二级": level2})

                    # 匹配分类信息
                    df1['形式一级'] = ""
                    df1['形式二级'] = ""
                    df1['功能一级'] = ""
                    df1['功能二级'] = ""

                    for idx, row in df1.iterrows():
                        dialogue_content = row['内容']

                        # 匹配形式分类
                        form_match = find_best_match(dialogue_content, form_data)
                        if form_match:
                            df1.at[idx, '形式一级'] = form_match['形式一级']
                            df1.at[idx, '形式二级'] = form_match['形式二级']
                            form_data.remove(form_match)

                        # 匹配功能分类
                        func_match = find_best_match(dialogue_content, func_data)
                        if func_match:
                            df1.at[idx, '功能一级'] = func_match['功能一级']
                            df1.at[idx, '功能二级'] = func_match['功能二级']
                            func_data.remove(func_match)

                    # 准备输出数据
                    result_df = df1[['时间', '角色', '内容', '形式一级', '形式二级', '功能一级', '功能二级']]

                    # 创建Excel文件（临时存储）
                    excel_output = BytesIO()
                    with pd.ExcelWriter(excel_output, engine='xlsxwriter') as writer:
                        # 先写入数据但不应用格式
                        result_df.to_excel(writer, sheet_name='结果', startrow=2, index=False, header=False)

                        workbook = writer.book
                        worksheet = writer.sheets['结果']

                        # 定义格式
                        title_format = workbook.add_format({
                            'font_size': 20,
                            'bold': True,
                            'align': 'center',
                            'valign': 'vcenter'
                        })

                        header_format = workbook.add_format({
                            'font_size': 14,
                            'bold': True,
                            'align': 'center',
                            'valign': 'vcenter',
                            'border': 1
                        })

                        content_format = workbook.add_format({
                            'font_size': 12,
                            'bold': False,
                            'valign': 'vcenter',
                            'border': 1
                        })

                        # 写入标题
                        worksheet.merge_range('A1:G1', '语音转写及编码结果展示表', title_format)

                        # 写入列名
                        headers = ['时间', '角色', '内容', '形式一级', '形式二级', '功能一级', '功能二级']
                        for col_num, header in enumerate(headers):
                            worksheet.write(1, col_num, header, header_format)

                        # 设置列宽
                        column_widths = [10, 10, 40, 15, 15, 15, 15]
                        for col_num, width in enumerate(column_widths):
                            worksheet.set_column(col_num, col_num, width)

                        # 应用内容格式
                        for row_num, row_data in enumerate(result_df.itertuples(index=False), start=2):
                            for col_num, value in enumerate(row_data):
                                worksheet.write(row_num, col_num, value, content_format)

                    excel_output.seek(0)
                    valid_files.append((video_id, excel_output))
                    print(f"成功处理 video_id: {video_id}")

                except Exception as e:
                    error_msg = str(e)
                    failed_ids.append(f"{video_id}: {error_msg}")
                    print(f"处理 video_id {video_id} 失败: {error_msg}")
                    continue

            # 检查是否有成功生成的文件
            if not valid_files:
                return f"所有video_id处理失败: {', '.join(failed_ids)}", 400

            # 将所有成功生成的Excel文件添加到ZIP
            with zipfile.ZipFile(temp_zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                for video_id, excel_stream in valid_files:
                    # 重置流指针
                    excel_stream.seek(0)
                    # 向ZIP添加文件，使用video_id作为文件名前缀
                    zipf.writestr(
                        f"merged_{video_id}.xlsx",
                        excel_stream.read()
                    )

            # 构建ZIP文件响应
            with open(temp_zip_path, 'rb') as f:
                zip_content = f.read()

            response = make_response(zip_content)
            # 生成ZIP文件名（包含前5个video_id，超出部分用...表示）
            zip_filename = f"merged_{'-'.join(video_ids[:5])}{'...' if len(video_ids) > 5 else ''}.zip"
            response.headers["Content-Disposition"] = f"attachment; filename={zip_filename}"
            response.headers["Content-type"] = "application/zip"

            # 添加自定义响应头，提示成功和失败数量
            response.headers["X-Success-Count"] = str(len(valid_files))
            response.headers["X-Failed-Count"] = str(len(failed_ids))

            return response

    except Exception as e:
        return f"处理文件时出错: {str(e)}", 500
    finally:
        # 清理临时文件
        if 'temp_zip_path' in locals() and os.path.exists(temp_zip_path):
            try:
                os.remove(temp_zip_path)
            except:
                pass













# @app.route('/api/module4')
# def call_module4():
#
#     return send_file(save_path, mimetype='image/jpeg')



if __name__ == '__main__':
    api_key1 = os.environ.get("DASHSCOPE_API_KEY", "")
    APPID = os.environ.get("IFLYTEK_APPID", "")
    SECRET_KEY = os.environ.get("IFLYTEK_SECRET_KEY", "")
    init_user_file()
    load_task_history()  # ✅ 启动时加载历史
    recover_broken_tasks()
    app.run(host = "0.0.0.0",debug=True, port=5000)


