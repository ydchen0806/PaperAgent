import os, re, sys, textwrap, shutil
from pathlib import Path
import requests
import fitz
from PIL import Image
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

OUT = Path('artifact')
ASSET = OUT / 'assets'
OUT.mkdir(exist_ok=True)
ASSET.mkdir(exist_ok=True)
DOCX = OUT / 'Pelican_Unify_3.0_Original_Paper_Figures_Research_Plan_v3.docx'

UA={'User-Agent':'Mozilla/5.0 research-report-builder/1.0'}

def get(url, path, timeout=90):
    path=Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    r=requests.get(url, headers=UA, timeout=timeout)
    r.raise_for_status()
    path.write_bytes(r.content)
    print('downloaded', url, len(r.content))
    return path

def download_img(name, url):
    ext=Path(url.split('?')[0]).suffix.lower()
    if ext not in ['.png','.jpg','.jpeg','.webp']:
        ext='.png'
    p=ASSET/(name+ext)
    try:
        get(url,p)
        # normalize to PNG/JPEG accepted by Word
        im=Image.open(p); im.load()
        if im.mode not in ('RGB','RGBA'):
            im=im.convert('RGB')
        if ext=='.webp':
            p2=ASSET/(name+'.png'); im.save(p2); p.unlink(); p=p2
        return p
    except Exception as e:
        print('IMG FAIL',name,url,repr(e))
        return None

def arxiv_pdf(arxiv_id):
    p=ASSET/(arxiv_id.replace('.','_')+'.pdf')
    if not p.exists():
        for url in [f'https://arxiv.org/pdf/{arxiv_id}', f'https://export.arxiv.org/pdf/{arxiv_id}']:
            try:
                get(url,p,120); break
            except Exception as e:
                print('PDF endpoint fail',url,repr(e))
        else:
            return None
    return p

def crop_pdf_figure(arxiv_id, patterns, out_name, above_frac=0.48, extra_below=18, fallback_page=0):
    pdf=arxiv_pdf(arxiv_id)
    if not pdf: return None
    doc=fitz.open(pdf)
    found=None
    for i,page in enumerate(doc):
        blocks=page.get_text('blocks')
        for b in blocks:
            txt=' '.join(str(b[4]).split())
            if any(re.search(p,txt,re.I) for p in patterns):
                found=(i,b); break
        if found: break
    page_idx=found[0] if found else min(fallback_page,len(doc)-1)
    page=doc[page_idx]
    W,H=page.rect.width,page.rect.height
    if found:
        b=found[1]
        cap_y0=float(b[1]); cap_y1=float(b[3])
        y0=max(0, cap_y0-H*above_frac)
        y1=min(H, cap_y1+extra_below)
        clip=fitz.Rect(20,y0,W-20,y1)
    else:
        clip=fitz.Rect(15,15,W-15,H*0.82)
    pix=page.get_pixmap(matrix=fitz.Matrix(2.0,2.0),clip=clip,alpha=False)
    out=ASSET/(out_name+'.png')
    pix.save(out)
    print('cropped',arxiv_id,'page',page_idx+1,'->',out,'found',bool(found))
    return out

# ---------- original author assets ----------
orig = {}
urls = {
 'rtx_arch':'https://robotic-transformer-x.github.io/img/algorithm.png',
 'rtx_result':'https://robotic-transformer-x.github.io/img/rt1x.png',
 'octo_arch':'https://octo-models.github.io/architecture.jpg',
 'cross_arch':'https://crossformer-model.github.io/static/images/crossformer_teaser.png',
 'cross_result':'https://crossformer-model.github.io/static/images/graph.png',
 'uva_joint':'https://raw.githubusercontent.com/unified-video-action-model/unified-video-action-model.github.io/main/static/images/4video_act_compare.png',
 'uva_forward':'https://raw.githubusercontent.com/unified-video-action-model/unified-video-action-model.github.io/main/static/images/8forward_dynmic_env.png',
 'xr1_arch':'https://raw.githubusercontent.com/Open-X-Humanoid/XR-1/main/assets/images/xr1_teaser.png',
 'xr1_result':'https://raw.githubusercontent.com/Open-X-Humanoid/XR-1/main/assets/images/Dual-Arm%20Franka_results.png',
 'xtok_umap':'https://raw.githubusercontent.com/X-Square-Robot/X-Tokenizer_projectPage/main/assets/figures/fig2_embedding_umap.png',
 'xtok_usage':'https://raw.githubusercontent.com/X-Square-Robot/X-Tokenizer_projectPage/main/assets/figures/fig3a_usage.png',
}
for k,u in urls.items(): orig[k]=download_img(k,u)

# PDF-native screenshots/crops: actual paper pages/figures, no redraw.
orig['octo_zero']=crop_pdf_figure('2405.12213',[r'Fig\.\s*5\s*:'], 'octo_fig5_zero_shot',0.36,fallback_page=5)
orig['octo_scale']=crop_pdf_figure('2405.12213',[r'Fig\.\s*6\s*:'], 'octo_fig6_scaling',0.33,fallback_page=7)
orig['fast_main']=crop_pdf_figure('2501.09747',[r'Fig\.\s*1\s*:'], 'fast_fig1_training_speed',0.58,fallback_page=0)
orig['fast_tokenizer']=crop_pdf_figure('2501.09747',[r'Fig\.\s*4\s*:'], 'fast_fig4_tokenizer',0.48,fallback_page=4)
orig['pi05_main']=crop_pdf_figure('2504.16054',[r'Fig(?:ure)?\.?\s*1\s*:'], 'pi05_fig1',0.52,fallback_page=0)
orig['pi05_result']=crop_pdf_figure('2504.16054',[r'Fig(?:ure)?\.?\s*[45]\s*:'], 'pi05_result',0.42,fallback_page=6)
orig['mot_arch']=crop_pdf_figure('2411.04996',[r'Figure\s*1\s*:',r'Fig\.\s*1\s*:'], 'mot_fig1_arch',0.50,fallback_page=1)
orig['mot_result']=crop_pdf_figure('2411.04996',[r'Figure\s*4\s*:',r'Fig\.\s*4\s*:'], 'mot_fig4_efficiency',0.42,fallback_page=5)

# ---------- Word helpers ----------
def set_cell_shading(cell, fill):
    tcPr=cell._tc.get_or_add_tcPr(); shd=tcPr.find(qn('w:shd'))
    if shd is None: shd=OxmlElement('w:shd'); tcPr.append(shd)
    shd.set(qn('w:fill'),fill)

def set_repeat_table_header(row):
    trPr=row._tr.get_or_add_trPr(); tblHeader=OxmlElement('w:tblHeader'); tblHeader.set(qn('w:val'),'true'); trPr.append(tblHeader)

def set_cell_margins(cell, top=90, start=90, bottom=90, end=90):
    tc=cell._tc; tcPr=tc.get_or_add_tcPr(); tcMar=tcPr.first_child_found_in('w:tcMar')
    if tcMar is None: tcMar=OxmlElement('w:tcMar'); tcPr.append(tcMar)
    for m,v in [('top',top),('start',start),('bottom',bottom),('end',end)]:
        node=tcMar.find(qn('w:'+m))
        if node is None: node=OxmlElement('w:'+m); tcMar.append(node)
        node.set(qn('w:w'),str(v)); node.set(qn('w:type'),'dxa')

def add_hyperlink(paragraph, text, url):
    part=paragraph.part
    rid=part.relate_to(url,'http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink',is_external=True)
    hyperlink=OxmlElement('w:hyperlink'); hyperlink.set(qn('r:id'),rid)
    r=OxmlElement('w:r'); rPr=OxmlElement('w:rPr')
    color=OxmlElement('w:color'); color.set(qn('w:val'),'0563C1'); rPr.append(color)
    u=OxmlElement('w:u'); u.set(qn('w:val'),'single'); rPr.append(u)
    r.append(rPr); t=OxmlElement('w:t'); t.text=text; r.append(t); hyperlink.append(r); paragraph._p.append(hyperlink)

def add_pic(doc, path, caption, source=None, width=6.35):
    if path and Path(path).exists():
        p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
        try: p.add_run().add_picture(str(path),width=Inches(width))
        except Exception as e: p.add_run('[图片嵌入失败: %s]'%e)
    else:
        p=doc.add_paragraph('[该原图下载失败，见来源链接]'); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    c=doc.add_paragraph(caption); c.alignment=WD_ALIGN_PARAGRAPH.CENTER
    for r in c.runs: r.italic=True; r.font.size=Pt(9); r.font.color.rgb=RGBColor(80,80,80)
    if source:
        s=doc.add_paragraph(); s.alignment=WD_ALIGN_PARAGRAPH.CENTER; add_hyperlink(s,'原图 / 论文来源',source)

def bullet(doc, text, level=0):
    p=doc.add_paragraph(style='List Bullet' if level==0 else 'List Bullet 2'); p.add_run(text); return p

def add_paper(doc, idx, title, meta, bullets, figs):
    doc.add_heading(f'{idx}. {title}', level=2)
    p=doc.add_paragraph(); r=p.add_run(meta); r.bold=True; r.font.color.rgb=RGBColor(58,73,92)
    for b in bullets: bullet(doc,b)
    for f in figs: add_pic(doc,*f)

# ---------- build report ----------
doc=Document()
sec=doc.sections[0]; sec.top_margin=Inches(0.65); sec.bottom_margin=Inches(0.65); sec.left_margin=Inches(0.72); sec.right_margin=Inches(0.72)
styles=doc.styles
styles['Normal'].font.name='Arial'; styles['Normal']._element.rPr.rFonts.set(qn('w:eastAsia'),'Microsoft YaHei'); styles['Normal'].font.size=Pt(10.5)
for nm,size,color in [('Title',24,'17365D'),('Heading 1',17,'17365D'),('Heading 2',13,'2F5597'),('Heading 3',11,'365F91')]:
    st=styles[nm]; st.font.name='Arial'; st._element.rPr.rFonts.set(qn('w:eastAsia'),'Microsoft YaHei'); st.font.size=Pt(size); st.font.color.rgb=RGBColor.from_string(color)

p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
r=p.add_run('Pelican-Unify 3.0：多本体 × 多模态统一表征与 VLM–DiT/WAM 架构调研'); r.bold=True; r.font.size=Pt(22); r.font.color.rgb=RGBColor(23,54,93)
p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; r=p.add_run('Original-paper-figure edition · 2026-08-19'); r.italic=True; r.font.size=Pt(10); r.font.color.rgb=RGBColor(90,90,90)

box=doc.add_table(rows=1, cols=1); box.alignment=WD_TABLE_ALIGNMENT.CENTER; cell=box.cell(0,0); set_cell_shading(cell,'EAF2F8'); set_cell_margins(cell,150,180,150,180)
cell.paragraphs[0].add_run('交付口径：文档中的文献图均来自作者论文 PDF 截图或作者官方项目页的原始 figure asset；不使用我方重绘图。重点回答：统一 representation 如何兼容多本体/多模态并支持 scaling；VLM 与 WAM/DiT 如何 fusion；pretraining 如何无痛接 post-training。').bold=True

doc.add_heading('1. 需求解读与设计约束',level=1)
for x in [
 '多本体：单臂、双臂、移动操作、humanoid 等不同 DoF / action space / control frequency，新增本体时不应重做整套 tokenizer/codebook。',
 '多模态：RGB / multi-view / language / proprioception / action / future video，以及 Ego/human video 等缺少原生 robot action 的数据。',
 '适合预训练与 scaling：数据量、本体数、视觉 token 数增加后，计算复杂度和 negative transfer 必须可控。',
 '无痛 post-training：预训练 backbone/representation 应可通过小 adapter/head 或少量 finetuning 适配新机器人与新任务。',
 '结构线：representation 与 VLM–DiT fusion 是两条可拆成小论文的研究线；但最终要能汇合到同一 WAM codebase。']:
    bullet(doc,x)

doc.add_heading('2. 文献地图：我们真正需要对比的路线',level=1)
t=doc.add_table(rows=1,cols=6); t.alignment=WD_TABLE_ALIGNMENT.CENTER; t.style='Table Grid'
heads=['工作','核心统一层','多本体','Ego/异构模态','Scaling 证据','对 Pelican 的意义']
for i,h in enumerate(heads): t.rows[0].cells[i].text=h; set_cell_shading(t.rows[0].cells[i],'D9EAF7'); t.rows[0].cells[i].vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
set_repeat_table_header(t.rows[0])
rows=[
('RT-X / Open X','canonical action + shared policy','强','弱','多机器人数据正迁移','最经典基线；但 action space 仍人工对齐'),
('Octo','token/readout interface','强','中','800k trajectories；模型/数据扩展','说明“统一”可放在接口而非所有 token 同构'),
('CrossFormer','variable-length seq2seq','很强','中','900k trajectories / 20 embodiments','无需固定维度动作对齐，适合 morphology/set 思路'),
('UVA','joint video-action latent','中','强','视频与动作联合表征','Pelican 旧 latent z 的直接祖先；需重新验证而不是机械恢复'),
('FAST','compressed action tokens','中','弱','10k+ robot hours；约 5× training speed','适合 efficient pretraining，但新增本体/连续精控仍需验证'),
('π0.5','heterogeneous co-training + flow expert','强','强','web + robot heterogeneous mixture','说明大规模异构联合训练和连续 action expert 的现实可行性'),
('XR-1','unified vision-motion code','强','强','跨本体 pretrain→finetune','与我们最接近；需要在 extensibility 上超越'),
('X-Tokenizer','cross-embodiment tokenizer','强','弱-中','大规模动作 tokenizer','证明 tokenizer 路线拥挤，不能只把“统一 token”当创新'),
('MoT','modality-specific compute + global communication','非机器人','强','更低 multimodal pretraining FLOPs','指导 VLM–DiT fusion：共享通信、分离模态计算')]
for row in rows:
    cells=t.add_row().cells
    for i,v in enumerate(row): cells[i].text=v; set_cell_margins(cells[i],70,70,70,70)

# papers
add_paper(doc,'3.1','Open X-Embodiment / RT-X','arXiv:2310.08864 · 多机器人共享策略 / canonical action baseline',[
 '核心验证：跨 21 个机构、22 类 robot embodiment 的多机器人联合训练，比较 single-dataset 与 RT-1-X/RT-2-X 的真实机器人成功率。',
 '指标：real-robot task success rate；seen/in-domain 与跨机器人 transfer。',
 '局限：动作对齐依赖预先定义的 gripper-frame / 7D 类 canonical action，不直接解决 humanoid/Ego 的开放维度问题。'],[
 (orig['rtx_arch'],'RT-X / Open X-Embodiment 作者官方原图：模型与统一动作接口示意。','https://arxiv.org/abs/2310.08864'),
 (orig['rtx_result'],'RT-1-X 作者官方真实机器人结果图：用于观察多机器人联合训练的正迁移。','https://robotic-transformer-x.github.io/')])

add_paper(doc,'3.2','Octo: An Open-Source Generalist Robot Policy','arXiv:2405.12213 · 800k trajectories · flexible observation/action interface',[
 '数据：Open X-Embodiment 中约 800k robot demonstrations；9 个真实机器人 setup，部分新 observation/action space 仅约 100 demos finetune。',
 '指标：zero-shot success、finetuning success、data-mixture/model-size ablation。',
 '关键启发：block-wise token/readout interface 允许新增 observation 与 action head；“统一”不等于所有模态共用一种 tokenizer。'],[
 (orig['octo_arch'],'Octo Figure 2 原图：token/readout 式模型架构与可插拔 observation/action space。','https://arxiv.org/abs/2405.12213'),
 (orig['octo_zero'],'Octo 论文 Fig.5 原始 PDF 截图：真实机器人 zero-shot 结果。','https://arxiv.org/pdf/2405.12213'),
 (orig['octo_scale'],'Octo 论文 Fig.6 原始 PDF 截图：模型规模增大时 zero-shot success 的 scaling 趋势。','https://arxiv.org/pdf/2405.12213')])

add_paper(doc,'3.3','CrossFormer: Scaling Cross-Embodied Learning','arXiv:2408.11812 / CoRL · 900k trajectories / 20 embodiments',[
 '覆盖 manipulation、navigation、locomotion、aviation；同一网络权重控制多种机器人。',
 '核心验证：specialist vs shared CrossFormer；seen/unseen embodiment、跨技能类别的 real-robot success。',
 '关键启发：把跨本体问题 cast 成 variable-length sequence-to-sequence，减少固定 action vector 的架构假设。'],[
 (orig['cross_arch'],'CrossFormer 作者官方原始 teaser / architecture figure。','https://arxiv.org/abs/2408.11812'),
 (orig['cross_result'],'CrossFormer 作者官方原始结果图：不同技能/本体与数据规模下的表现。','https://crossformer-model.github.io/')])

add_paper(doc,'3.4','UVA: Unifying Video and Action Representations','arXiv:2503.00200 · joint video-action representation',[
 '核心问题：未来视频预测与动作学习是否能共享 latent；video supervision 能否提升 policy learning。',
 '验证建议对我们最直接：恢复旧 latent z 时必须保留 UVA-style “no-z / old-z / constrained-z” 对照，而不是只看最终 success。',
 '指标：policy success、forward/inverse dynamics、不同 video/action coupling 设计的增益。'],[
 (orig['uva_joint'],'UVA 作者官方原图：video/action 联合训练对 policy learning 的比较。','https://arxiv.org/abs/2503.00200'),
 (orig['uva_forward'],'UVA 作者官方原图：forward dynamics / environment generalization 结果。','https://arxiv.org/abs/2503.00200')])

add_paper(doc,'3.5','FAST: Efficient Action Tokenization for VLA','arXiv:2501.09747 · DCT + BPE action tokenizer',[
 '训练规模：通用 FAST+ tokenizer 基于约 1M real robot action sequences；π0-FAST 在 10k+ robot hours 规模上验证。',
 '核心指标：training iterations / wall-clock efficiency、token compression、dexterous task success、zero-shot DROID generalization。',
 '对我们：适合做“efficient pretraining interface”基线，但不要默认 discrete tokenizer 就是最终 unified representation。'],[
 (orig['fast_tokenizer'],'FAST 论文 Fig.4 原始 PDF 截图：DCT→quantize→BPE 的 tokenizer pipeline。','https://arxiv.org/pdf/2501.09747'),
 (orig['fast_main'],'FAST 论文 Fig.1 原始 PDF 截图：π0-FAST 的训练效率与任务展示。','https://arxiv.org/pdf/2501.09747')])

add_paper(doc,'3.6','π0.5: VLA with Open-World Generalization','arXiv:2504.16054 · heterogeneous co-training + continuous flow action expert',[
 '核心验证：机器人动作数据、web vision-language 数据、高层语义/子任务监督混合训练，对 unseen environment / instruction generalization 的贡献。',
 '指标：真实机器人任务 success / task completion、OOD scene/object/instruction generalization，以及 data-mixture ablation。',
 '对我们：多模态并不要求每个 sample 具有完整 modality；缺 action 的 web/Ego 数据可通过相应 objective 参与预训练。'],[
 (orig['pi05_main'],'π0.5 论文 PDF 原始 Fig.1/首个核心图截图。','https://arxiv.org/pdf/2504.16054'),
 (orig['pi05_result'],'π0.5 论文 PDF 原始结果图截图（自动定位 Fig.4/5，若版本编号变化则取对应结果页）。','https://arxiv.org/pdf/2504.16054')])

add_paper(doc,'3.7','XR-1: Unified Vision–Motion Representations','arXiv:2511.02776 · ICML 2026 Oral · cross-embodiment pretraining',[
 '官方代码支持 heterogeneous dataset sample：Ego4D + TienKung2/UR/Franka；训练分 representation/pretrain/post-train 三阶段。',
 '核心验证：多种机器人、本体、任务的真实机器人 success，以及 unified vision-motion code 的消融。',
 '我们必须超越的点：新增 embodiment / modality 时是否需要重新训练 VQ/tokenizer/codebook；如果需要，可扩展性仍不够优雅。'],[
 (orig['xr1_arch'],'XR-1 作者官方 teaser：Unified Vision-Motion representation 与跨本体预训练。','https://arxiv.org/abs/2511.02776'),
 (orig['xr1_result'],'XR-1 作者官方真实机器人结果图：Dual-Arm Franka。','https://github.com/Open-X-Humanoid/XR-1')])

add_paper(doc,'3.8','X-Tokenizer: Cross-Embodiment Action Tokenization','2026 · learned cross-embodiment action tokenizer',[
 '核心目的：让动作 token 在不同 robot action distributions 间形成共享语义空间。',
 '验证重点：codebook usage / embedding structure、跨本体迁移和下游 VLA 性能。',
 '对我们：说明“universal action tokenizer”已经是拥挤赛道；Pelican 的创新应进一步解决 Ego/action-free data、open embodiment extensibility 和 WAM coupling。'],[
 (orig['xtok_umap'],'X-Tokenizer 作者官方原图：semantic embedding / UMAP。','https://github.com/X-Square-Robot/X-Tokenizer_projectPage'),
 (orig['xtok_usage'],'X-Tokenizer 作者官方原图：跨数据/本体的 codebook usage。','https://github.com/X-Square-Robot/X-Tokenizer_projectPage')])

add_paper(doc,'3.9','Mixture-of-Transformers (MoT)','arXiv:2411.04996 / TMLR · sparse scalable multimodal transformer',[
 '不是机器人论文，但直接回答 VLM–DiT fusion 的 scaling 问题：保留跨模态 global communication，同时把 non-embedding parameters 按 modality 分开。',
 '指标：multimodal pretraining loss/benchmark 与 pretraining FLOPs；重点不是“更深 fusion”，而是 shared communication + modality-specific compute。',
 '对 Pelican：可用来设计 video/action/state token 的 shared attention 与 modality-specific FFN/AdaLN，避免 dense joint attention 随 token 长度爆炸。'],[
 (orig['mot_arch'],'MoT 论文 Figure 1 原始 PDF 截图：Mixture-of-Transformers 架构。','https://arxiv.org/pdf/2411.04996'),
 (orig['mot_result'],'MoT 论文 Figure 4 原始 PDF 截图：计算效率 / scaling 相关结果。','https://arxiv.org/pdf/2411.04996')])

# Five executable methods
doc.add_page_break(); doc.add_heading('4. 我们可执行的 5 个方法（统一 codebase 下公平验证）',level=1)
methods=[
('方案 A：Canonical Physical Interface + Embodiment Residual','先把 native action/state 映射到 EEF-relative pose/delta、gripper、base motion 等物理 canonical space；额外保留 embodiment/morphology residual condition。','最低成本、最强 baseline；先验证 multi-robot pooling 是否因为物理对齐而从 negative transfer 变 positive transfer。','RoboTwin + Open X subset + DROID；后续 RoboDojo。'),
('方案 B：Fixed-K Predictive Behavior Latents','用固定 K=16/32 的 latent/query 从 VLM/video/state 中抽取 predictive behavior representation，同时监督 future visual feature / EEF trace / action。缺 action 的 Ego 只计算可用的 future/trajectory objective。','最符合“统一表征 + Ego + scaling”；K 固定使计算不随视角/本体数线性膨胀。','RoboTwin + LIBERO + Ego4D subset；cross-embodiment held-out。'),
('方案 C：Morphology / Part Token Set','把 robot state/action 表示为 variable-length part tokens（joint、EEF、gripper、base、camera），用 set/sequence transformer 建模；新本体只新增 token metadata，不改 backbone shape。','最直接解决 variable DoF / humanoid 扩展；与 CrossFormer 思路兼容，但进一步显式加入 morphology semantics。','Open X subset（Franka/WidowX/UR/ALOHA）+ humanoid/dual-arm subset。'),
('方案 D：FAST-style Discrete Pretrain → Continuous Flow Post-train','预训练阶段用 FAST/压缩 action token 做高吞吐 next-token representation learning；post-training 保留连续 flow action expert，必要时 stop-gradient/knowledge-insulation。','把“训练效率”和“精细控制”拆开；非常适合后续大规模 scaling。','DROID/Open X 大规模预训练；RoboTwin/LIBERO post-train；统计 GPU-hours 与动作延迟。'),
('方案 E：Sparse Interleaved VLM–WAM Fusion','不做每层 dense concat；每隔 N 层让固定 behavior queries 与 VLM semantic tokens / video-action DiT tokens gated cross-attend；video/action 使用 modality-specific FFN/AdaLN。','直接对应领导提出的 VLM 如何 fusion + DiT 结构；可独立成结构小论文，也适合大模型 FLOPs 控制。','RoboTwin + LIBERO；先单本体验证结构，再增加 2/4/8 embodiments。')]
for i,(name,idea,why,data) in enumerate(methods,1):
    doc.add_heading(name,level=2)
    bullet(doc,'实现：'+idea); bullet(doc,'为什么值得测：'+why); bullet(doc,'首轮数据：'+data)

# Validation matrix
doc.add_heading('5. 核心验证方案、指标与数据集',level=1)
vt=doc.add_table(rows=1,cols=5); vt.style='Table Grid'; vt.alignment=WD_TABLE_ALIGNMENT.CENTER
for i,h in enumerate(['验证问题','数据集','核心对照','主指标','Go / No-Go']): vt.rows[0].cells[i].text=h; set_cell_shading(vt.rows[0].cells[i],'D9EAF7')
set_repeat_table_header(vt.rows[0])
valrows=[
('多本体是否正迁移','RoboTwin + Open X subset','single robot vs pooled vs canonicalized','Seen/Unseen SR；Transfer Gain','held-out embodiment 不劣于 single baseline，且平均 +3–5pt'),
('Ego/缺 action 数据是否有用','Ego4D subset + robot data','robot-only vs +Ego future objective','SR；linear probe；future-feature error','新增 Ego 后 robot SR/representation probe 稳定提升'),
('latent 是否真的必要','RoboTwin/LIBERO','no-z / old-z / K=16/32 predictive-z','SR；probe；attention entropy','新 z 在至少 2 类 benchmark 稳定优于 old-z'),
('新增本体成本','Open X held-out robot','retrain tokenizer vs adapter/head only','post-train demos to 90% SR','新本体无需重做 backbone/tokenizer，数据量显著下降'),
('fusion 是否值得','RoboTwin/LIBERO','MLP cond / cross-attn / sparse interleaved / dense joint','SR；GPU-h；peak mem；latency','同等性能下更省算力，或同等算力明显更高 SR'),
('是否可 scaling','2→4→8 embodiments；D→2D→4D','固定架构，增加 data/embodiment','scaling slope；negative transfer rate','性能随 data/embodiment 非负增长且结构不改 shape')]
for row in valrows:
    cells=vt.add_row().cells
    for i,v in enumerate(row): cells[i].text=v; set_cell_margins(cells[i],70,70,70,70)

# Dataset detail
doc.add_heading('6. 推荐验证数据集分层',level=1)
for s in [
 '快速结构验证：RoboTwin（clean/randomized，多任务，适合一周内验证 representation/fusion）。',
 '长程任务泛化：LIBERO（Spatial/Object/Goal/Long，适合 action expert、instruction generalization）。',
 '多本体预训练：Open X-Embodiment 子集（优先选 Franka/WidowX/UR/ALOHA/双臂，避免一开始吞全量）。',
 '真实世界异构机器人：DROID（Franka、场景多，适合 FAST / post-training / OOD environment）。',
 'Human/Ego：Ego4D 小子集（只做 future feature / hand-trajectory / pseudo motion supervision，不强求 robot action）。',
 'XR-1 sample：作为 unified vision-motion / Ego+robot 数据管线 sanity check。',
 '真机最终验证：RoboDojo / 组内真机；重点 held-out embodiment + unseen scene，而不是只复现 seen task。']:
    bullet(doc,s)

doc.add_heading('7. 8 月底应交付的最小实验包',level=1)
for x in [
 'Week 1：统一 dataloader + baseline（当前 Pelican、Octo-like interface、XR-1-style tokenizer/latent baseline）。',
 'Week 2：A/B/C representation 三路短跑；每路固定训练预算，先看 transfer 与 representation probe。',
 'Week 3：D/E efficiency + fusion；报告 GPU-hours、peak memory、throughput 与 success。',
 'Week 4：把最优 1–2 条扩大到 4–8 embodiments / 更多数据，并做一次新本体 post-training。',
 '最终决策不是“最高单点 SR”，而是：跨本体正迁移 + 可吃 Ego + 新本体成本低 + scaling slope 好 + post-train 顺滑。']:
    bullet(doc,x)

doc.add_heading('8. 推荐优先级',level=1)
p=doc.add_paragraph(); r=p.add_run('第一优先：B Fixed-K Predictive Behavior Latents + A Canonical Physical Interface'); r.bold=True; r.font.color.rgb=RGBColor(192,80,77)
bullet(doc,'原因：这两条最直接回答“统一 representation、多本体、Ego、适合预训练、无痛 post-training”五个要求，且能用现有 Pelican/UVA codebase 快速验证。')
p=doc.add_paragraph(); r=p.add_run('第二优先：E Sparse Interleaved VLM–WAM Fusion'); r.bold=True; r.font.color.rgb=RGBColor(79,129,189)
bullet(doc,'原因：对应 VLM 如何 fusion / DiT 结构，可独立成结构论文；但应在 representation baseline 稳定后再做大规模联合训练。')
bullet(doc,'D FAST→Flow 作为 scaling/效率线强基线；C Morphology Token Set 作为 humanoid/新本体扩展的高潜力备选。')

doc.add_heading('9. 参考文献 / 原始来源',level=1)
refs=[
('Open X-Embodiment / RT-X','https://arxiv.org/abs/2310.08864'),('Octo','https://arxiv.org/abs/2405.12213'),('CrossFormer','https://arxiv.org/abs/2408.11812'),('UVA','https://arxiv.org/abs/2503.00200'),('FAST','https://arxiv.org/abs/2501.09747'),('π0.5','https://arxiv.org/abs/2504.16054'),('XR-1','https://arxiv.org/abs/2511.02776'),('MoT','https://arxiv.org/abs/2411.04996')]
for name,url in refs:
    p=doc.add_paragraph(); p.add_run(name+': '); add_hyperlink(p,url,url)

# footer
for section in doc.sections:
    fp=section.footer.paragraphs[0]; fp.alignment=WD_ALIGN_PARAGRAPH.CENTER
    rr=fp.add_run('Pelican-Unify 3.0 internal research plan · original paper/project figures'); rr.font.size=Pt(8); rr.font.color.rgb=RGBColor(120,120,120)

doc.save(DOCX)
print('SAVED',DOCX, DOCX.stat().st_size)
