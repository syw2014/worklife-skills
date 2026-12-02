# WorkLife Skills — 工作、学习与生活常用 AI Agent Skills 集合

> 面向工作、学习与生活高频场景的开放 AI Agent Skills 集合：覆盖**文档转换、EPUB 电子书精排、阅读与笔记整理、学习研究、写作辅助、知识管理与日常效率工具**。开箱即用，兼容 **SkillHub / Antigravity / Claude Code / Codex / WorkBuddy / OpenClaw** 等主流 Agent。
>
> **Practical everyday AI Agent Skills for work, study, writing & life.** Clean, cross-platform, and ready to install.

---

## 分类导航（Categories）

为了方便检索与维护，所有技能按使用场景分目录组织在 `skills/` 下：

| 分类目录 | 中文场景 | 适用内容 | 当前收录 |
| :--- | :--- | :--- | :---: |
| [`skills/reading/`](./skills/reading/) | **阅读与电子书** | 电子书精排制作、微信读书/Kindle/Apple Books 适配、长文阅读 | 1 |
| [`skills/productivity/`](./skills/productivity/) | **办公与效率** | 文档转换、表格与 PPT 处理、会议与日程效率 | 筹备中 |
| [`skills/learning/`](./skills/learning/) | **学习与研究** | 资料调研、书籍拆解、闪卡复习、专业学习辅助 | 筹备中 |
| [`skills/writing/`](./skills/writing/) | **写作与创作** | 选题梳理、结构打磨、排版润色、多平台分发 | 筹备中 |
| [`skills/knowledge/`](./skills/knowledge/) | **知识管理与笔记** | 知识库整理、笔记归档、信息剪藏与沉淀 | 筹备中 |
| [`skills/life/`](./skills/life/) | **生活实用工具** | 旅行规划、消费对比、习惯记录与日常小工具 | 筹备中 |

---

## 技能总表（All Skills）

### 阅读与电子书（`skills/reading/`）

| Skill | 核心能力 | 适用场景 / 关键词 | SkillHub 主页 |
| :--- | :--- | :--- | :--- |
| **[`epub-maker`](./skills/reading/epub-maker/)** | 将 **PDF（文字版 / Type 3 网页打印版 / 扫描版 OCR）、TXT、Markdown、Word (`.docx`)、PPT (`.pptx`)、图片/漫画/拍书截图** 一键重排为高品质 EPUB3 电子书。专项适配**微信读书**（日间 / 护眼 / 夜间深色模式与字体切换），自动生成 3:4 书架封面、双层级目录与严格 XML 校验。 | PDF 转 EPUB、微信读书导入格式错乱、Word/PPT/TXT/图片转电子书、Kindle / Apple Books / 墨水屏排版 | [SkillHub 详情页](https://skillhub.cn/skills/user_18966f99/epub-maker) |

---

## 快速安装（Quick Install）

### 方式一：通过 SkillHub CLI 安装（国内推荐，速度最快）

```bash
# 安装到跨 Agent 通用目录（Antigravity / Codex / Claude Code 等均可共享）
skillhub install epub-maker --namespace user_18966f99 --dir ~/.agents/skills

# 或指定安装到 Claude Code / WorkBuddy 目录
skillhub install epub-maker --namespace user_18966f99 --dir ~/.claude/skills
skillhub install epub-maker --namespace user_18966f99 --dir ~/.workbuddy/skills
```

### 方式二：通过 `npx skills` 从 GitHub 直接安装

```bash
npx skills add syw2014/worklife-skills
```

### 方式三：手动克隆到本地

```bash
git clone https://github.com/syw2014/worklife-skills.git
cp -r worklife-skills/skills/reading/epub-maker ~/.agents/skills/
```

---

## 目录规范与维护脚本

```text
worklife-skills/
├── README.md
├── LICENSE
├── scripts/
│   └── sync_skill.py          # 一键将仓库内技能同步到本机 Agent 目录并打包上传 ZIP
└── skills/
    ├── reading/
    │   └── epub-maker/
    │       ├── SKILL.md
    │       ├── requirements.txt
    │       ├── scripts/
    │       └── references/
    ├── productivity/
    ├── learning/
    ├── writing/
    ├── knowledge/
    └── life/
```

本地同步与打包示例：

```bash
# 将指定技能同步到 ~/.agents/skills 与 ~/.workbuddy/skills，并生成可上传的 ZIP 包
python3 scripts/sync_skill.py skills/reading/epub-maker --zip-out dist/
```

---

## License

本项目采用 [MIT License](./LICENSE) 开源，欢迎 Star、Fork 与提交 PR 一起共建实用的工作与生活 Skills。
