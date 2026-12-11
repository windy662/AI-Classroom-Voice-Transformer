import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Polygon
import matplotlib.font_manager as fm
from matplotlib.patches import FancyBboxPatch

from modules.bsd.calculate_score import ClassroomScorer
import os
from datetime import datetime
import io


class RadarChartGenerator:
    """雷达图生成器类，用于创建课堂评价的三角形雷达图"""
    
    def __init__(self, figsize=(21, 6), save_dir=None):
        """
        初始化雷达图生成器
        
        参数:
        figsize: 图形尺寸，默认(21, 6)
        save_dir: 保存目录，默认为 bsd/result/chart
        """
        # 设置中文字体
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei']
        plt.rcParams['axes.unicode_minus'] = False
        
        self.figsize = figsize
        self.save_dir = save_dir
        self.labels = ["师生行为", "教学话语", "师生情绪"]
        
        # 雷达图配置
        self.angles = [np.pi/2, 7*np.pi/6, 11*np.pi/6]  # 90°, 210°, 330°
        self.grid_radii = [20, 40, 60, 80, 100]
        
        # 颜色配置
        self.primary_color = '#4169E1'  # 深蓝色
        self.secondary_color = '#87CEEB'  # 浅蓝色
        self.text_color = 'gray'
        
    def _reorder_data(self, scores, labels):
        """
        重新排列数据，按照用户要求的位置：师生行为(上)，师生情绪(左下)，教学话语(右下)
        
        参数:
        scores: 原始分数列表 [师生行为, 教学话语, 师生情绪]
        labels: 原始标签列表
        
        返回:
        reordered_scores, reordered_labels: 重新排列后的数据
        """
        reordered_scores = [scores[0], scores[2], scores[1]]  # [师生行为, 师生情绪, 教学话语]
        reordered_labels = [labels[0], labels[2], labels[1]]  # ["师生行为", "师生情绪", "教学话语"]
        return reordered_scores, reordered_labels
    
    def _setup_figure(self):
        """
        设置图形和布局
        
        返回:
        fig: matplotlib图形对象
        ax_radar: 雷达图轴
        ax_text: 文本区域轴
        """
        fig = plt.figure(figsize=self.figsize)
        
        # 添加中间分割线
        fig.add_artist(plt.Line2D([0.45, 0.45], [0, 1], color='gray', linewidth=1, transform=fig.transFigure))
        
        # 左侧雷达图
        ax_radar = plt.subplot2grid((1, 2), (0, 0), projection='polar')
        ax_radar.set_position([0.05, 0.15, 0.3, 0.7])
        
        # 右侧文本区域
        ax_text = plt.subplot2grid((1, 2), (0, 1))
        ax_text.axis('off')
        ax_text.set_xlim(0, 1)
        ax_text.set_ylim(0, 1)
        ax_text.set_position([0.45, 0.15, 0.5, 0.7])
        
        return fig, ax_radar, ax_text
    
    def _draw_radar_chart(self, ax_radar, scores, labels):
        """
        绘制雷达图主体
        
        参数:
        ax_radar: 雷达图轴
        scores: 分数列表
        labels: 标签列表
        """
        angles = self.angles + self.angles[:1]  # 闭合图形
        triangle_scores = scores + scores[:1]  # 闭合图形
        
        # 绘制三角形雷达图
        ax_radar.plot(angles, triangle_scores, linewidth=3, color=self.primary_color)
        ax_radar.fill(angles, triangle_scores, alpha=0.6, color=self.primary_color)
        
        # 设置标签
        ax_radar.set_xticks(self.angles)
        ax_radar.set_xticklabels(labels, fontsize=14, fontweight='bold')
        
        # 设置y轴
        ax_radar.set_ylim(0, 120)
        ax_radar.set_yticks([])
        ax_radar.set_yticklabels([])
        
        # 绘制网格线
        self._draw_grid(ax_radar)
        
        # 关闭默认网格和边框
        ax_radar.grid(False)
        ax_radar.spines['polar'].set_visible(False)
    
    def _draw_grid(self, ax_radar):
        """
        绘制三角形网格线
        
        参数:
        ax_radar: 雷达图轴
        """
        for r in self.grid_radii:
            triangle_angles = self.angles + [self.angles[0]]  # 闭合三角形
            triangle_radii = [r] * len(triangle_angles)
            ax_radar.plot(triangle_angles, triangle_radii, color='gray', alpha=0.3, linewidth=0.5)
    
    def _draw_score_annotations(self, ax_radar, scores):
        """
        绘制分数标注和引出线
        
        参数:
        ax_radar: 雷达图轴
        scores: 分数列表 [师生行为, 师生情绪, 教学话语]
        """
        # 师生行为（上方）
        self._draw_annotation(ax_radar, self.angles[0], scores[0], -np.pi/4, 10, 5)
        
        # 师生情绪（左下）
        self._draw_annotation(ax_radar, self.angles[1], scores[1], -np.pi/4, -10, 20)
        
        # 教学话语（右下）
        self._draw_annotation(ax_radar, self.angles[2], scores[2], np.pi/4, 10, 5)
    
    def _draw_annotation(self, ax_radar, angle, score, offset_angle, x_offset, y_offset):
        """
        绘制单个分数标注
        
        参数:
        ax_radar: 雷达图轴
        angle: 角度
        score: 分数
        offset_angle: 偏移角度
        x_offset: x偏移
        y_offset: y偏移
        """
        # 计算引线坐标
        point1_angle = angle
        point1_r = score
        
        point2_angle = angle + offset_angle
        point2_r = 80
        
        # 计算水平延伸终点
        start_x = point2_r * np.cos(point2_angle)
        start_y = point2_r * np.sin(point2_angle)
        end_x = start_x + x_offset
        end_y = start_y
        end_r = np.sqrt(end_x**2 + end_y**2)
        end_angle = np.arctan2(end_y, end_x)
        
        # 绘制L型引线
        angles_line = [point1_angle, point2_angle, end_angle]
        radii_line = [point1_r, point2_r, end_r]
        ax_radar.plot(angles_line, radii_line, color='gray', linewidth=1.5)
        
        # 添加分数标注
        ax_radar.text(end_angle, end_r + y_offset, f'{score:.0f}',
                     horizontalalignment='left', verticalalignment='center',
                     fontsize=16, fontweight='bold', color=self.primary_color)
    
    def _draw_text_area(self, ax_text, scores, overall_score):
        """
        绘制右侧文本区域
        
        参数:
        ax_text: 文本区域轴
        scores: 重新排列后的分数列表 [师生行为, 师生情绪, 教学话语]
        overall_score: 综合得分
        """
        # 综合得分
        ax_text.text(0.31, 0.75, '综合课堂得分: ', fontsize=30, fontweight='bold',
                    color=self.text_color, transform=ax_text.transAxes)
        ax_text.text(0.60, 0.75, f'{overall_score:.0f}', fontsize=30, fontweight='bold',
                    color=self.primary_color, transform=ax_text.transAxes)
        
        # 分项得分
        y_positions = [0.55, 0.45, 0.35]
        score_labels = ['教学话语得分: ', '师生行为得分: ', '师生情绪得分: ']
        score_values = [scores[2], scores[0], scores[1]]  # 对应显示顺序
        
        for i, (label, score, y_pos) in enumerate(zip(score_labels, score_values, y_positions)):
            ax_text.text(0.40, y_pos, label, fontsize=20,
                        color=self.text_color, transform=ax_text.transAxes)
            ax_text.text(0.60, y_pos, f'{score:.0f}', fontsize=20,
                        color=self.secondary_color, transform=ax_text.transAxes)
    
    def create_radar_chart(self, scores=None, labels=None, title="课堂评价雷达图"):
        """
        创建等边三角形雷达图
        
        参数:
        scores: 分数列表，如果为None则自动获取
        labels: 标签列表，如果为None则使用默认标签
        title: 图表标题
        
        返回:
        fig: matplotlib图形对象
        overall_score: 综合得分
        scores: 分数列表
        """
        # 获取分数数据
        # if scores is None:
        #     scorer = ClassroomScorer(csv_files=csv_files,weight_file_path=weight_file_path)
        #     scores = scorer.get_scores()
        
        if labels is None:
            labels = self.labels
        
        # 重新排列数据
        reordered_scores, reordered_labels = self._reorder_data(scores, labels)
        
        # 设置图形
        fig, ax_radar, ax_text = self._setup_figure()
        
        # 绘制雷达图
        self._draw_radar_chart(ax_radar, reordered_scores, reordered_labels)
        
        # 绘制分数标注
        self._draw_score_annotations(ax_radar, reordered_scores)
        
        # 计算综合得分
        overall_score = np.mean(reordered_scores)
        
        # 绘制文本区域
        self._draw_text_area(ax_text, reordered_scores, overall_score)
        
        # 隐藏默认标题
        fig.suptitle('', fontsize=1)
        
        # 调整布局
        plt.tight_layout()
        
        return fig, overall_score, scores
    
    def generate_unique_filename(self, base_name="radar_chart", extension="png"):
        """
        生成不重复的文件名
        
        参数:
        base_name: 基础文件名
        extension: 文件扩展名
        
        返回:
        full_path: 完整文件路径
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{base_name}_{timestamp}.{extension}"
        full_path = os.path.join(self.save_dir, filename)
        
        # 如果文件仍然存在，添加序号
        counter = 1
        while os.path.exists(full_path):
            filename = f"{base_name}_{timestamp}_{counter}.{extension}"
            full_path = os.path.join(self.save_dir, filename)
            counter += 1
        
        return full_path
    
    def save_chart(self, fig, filename=None, dpi=300, **kwargs):
        """
        保存雷达图
        
        参数:
        fig: matplotlib图形对象
        filename: 文件名，如果为None则自动生成
        dpi: 分辨率
        **kwargs: 其他保存参数
        """
        # 确保保存目录存在
        os.makedirs(self.save_dir, exist_ok=True)
        
        # 生成文件名
        if filename is None:
            filename = self.generate_unique_filename()
        elif not os.path.isabs(filename):
            filename = os.path.join(self.save_dir, filename)
        
        # 保存图片
        default_kwargs = {
            'dpi': dpi,
            'bbox_inches': 'tight',
            'facecolor': 'white',
            'edgecolor': 'none'
        }
        default_kwargs.update(kwargs)
        
        fig.savefig(filename, **default_kwargs)
        return filename
    
    def generate_and_save(self, scores=None, labels=None, filename=None, show_details=True):
        """
        生成并保存雷达图的便捷方法
        
        参数:
        scores: 分数列表
        labels: 标签列表
        filename: 保存文件名
        show_details: 是否打印详细信息
        
        返回:
        fig: matplotlib图形对象
        overall_score: 综合得分
        save_path: 保存路径
        """
        # 生成雷达图
        fig, overall_score, actual_scores = self.create_radar_chart(scores, labels)
        
        # 打印详细信息
        if show_details:
            print("\n各维度得分:")
            for label, score in zip(self.labels, actual_scores):
                print(f"{label}: {score:.2f}")
            print(f"\n综合得分: {overall_score:.2f}")
        
        # 保存图片
        save_path = self.save_chart(fig, filename)
        
        if show_details:
            print(f"三角形雷达图已保存到: {save_path}")

        
        return fig, overall_score, save_path





if __name__ == "__main__":
    """
    主函数，用于打印详细信息并保存图片
    """
    csv_files = {
        '师生行为': r".\doc\师生行为.csv",
        '话语形式': r".\doc\话语形式.csv",
        '话语功能': r".\doc\话语功能.csv",
        '师生情绪': r".\doc\师生情绪.csv"
    }
    weight_file_path = r'.\result\weight\local_weight_vectors_20250801_115218.json'
    scorer = ClassroomScorer(csv_files=csv_files, weight_file_path=weight_file_path)
    scores = scorer.get_scores()


    save_dir = r"D:\soft\pycharm\code\pythonProject\1_10bsd项目\1_整体接口\radar_chart"
    generator = RadarChartGenerator(save_dir=save_dir)
    fig, overall_score, save_path = generator.generate_and_save(scores=scores)
    # 关闭图形以释放内存
    plt.close(fig)
