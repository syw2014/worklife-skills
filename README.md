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

| Skill | 最新版本 | 核心能力 | 详细文档 | 安装 / 下载 |
| :--- | :---: | :--- | :--- | :--- |
| **[`epub-maker`](./skills/reading/epub-maker/)** | [`v1.1.0`](https://github.com/syw2014/worklife-skills/releases/tag/epub-maker-v1.1.0) | 将 **PDF（文字版 / Type 3 网页打印版 / 扫描版 OCR）、TXT、Markdown、Word (`.docx`)、PPT (`.pptx`)、图片/漫画/拍书截图** 一键重排为高品质 EPUB3 电子书。支持**云端视觉优先（WorkBuddy/千问办公免装本地 OCR）**、扫描页图文分离保图、**微信读书**深色/护眼适配、3:4 封面与双层级目录。 | [代码与用法](./skills/reading/epub-maker/README.md) · [SKILL.md](./skills/reading/epub-maker/SKILL.md) | [SkillHub](https://skillhub.cn/skills/user_18966f99/epub-maker) · [Release ZIP](https://github.com/syw2014/worklife-skills/releases/tag/epub-maker-v1.1.0) |

---

## 版本发布记录（Releases）

本仓库为多技能合集，采用 **`<skill-slug>-v<semver>`** 的独立版本标签规范，方便每个技能独立迭代、按需下载：

| Release Tag | 发布日期 | 包含包与版本 | 说明 |
| :--- | :--- | :--- | :--- |
| [`epub-maker-v1.1.0`](https://github.com/syw2014/worklife-skills/releases/tag/epub-maker-v1.1.0) | 2026-12-02 | `epub-maker` (`v1.1.0`) · 附件 `epub-maker-v1.1.0.zip` | 新增云端/宿主能力优先三级 OCR 路由、Windows 全面兼容修复（UTF-8/路径/按需安装）、扫描页插图自动裁剪与深色模式线稿安全框 |
| [`epub-maker-v1.0.1`](https://github.com/syw2014/worklife-skills/releases/tag/epub-maker-v1.0.1) | 2026-12-02 | `epub-maker` (`v1.0.1`) · 附件 `epub-maker-v1.0.1.zip` | 首发全格式 EPUB3 精排制作技能，专项适配微信读书、SkillHub 与 WorkBuddy |

---

## 代码结构与开发规范（Codebase Guide）

```text
worklife-skills/
├── README.md                          # 仓库总览、分类导航与快速安装指南
├── LICENSE                            # MIT 开源协议
├── scripts/
│   └── sync_skill.py                  # 一键同步技能到本机 Agent 目录并打包上传 ZIP
└── skills/                            # 所有技能按场景分类存放
    ├── reading/                       # 阅读与电子书
    │   ├── README.md
    │   └── epub-maker/
    │       ├── SKILL.md               # Agent 元数据、触发词与工作流（SkillHub / Agent 读取）
    │       ├── README.md              # 面向开发者的代码架构与命令行使用说明
    │       ├── requirements.txt       # Python 依赖清单
    │       ├── scripts/               # 可执行脚本（epub_builder.py / convert_to_epub.py）
    │       └── references/            # 按需加载的深度参考文档
    ├── productivity/                  # 办公与效率
    ├── learning/                      # 学习与研究
    ├── writing/                       # 写作与创作
    ├── knowledge/                     # 知识管理与笔记
    └── life/                          # 生活实用工具
```

### 如何新增或贡献一个 Skill

1. **按场景放入对应分类目录**：在 `skills/<category>/<skill-slug>/` 下创建目录，至少包含 `SKILL.md`（供 AI Agent 与 SkillHub 解析）和 `README.md`（供人类开发者快速了解代码与用法）。
2. **保持路径跨平台可移植**：`SKILL.md` 和脚本中统一使用相对路径（如 `scripts/xxx.py`），避免硬编码本机绝对路径，并在 `requirements.txt` 中声明外部依赖。
3. **本地同步与打包发布**：
   ```bash
   # 同步到 ~/.agents/skills 与 ~/.workbuddy/skills，并打出干净的发布 ZIP
   python3 scripts/sync_skill.py skills/<category>/<skill-slug> --zip-out dist/

   # 校验并发布到 SkillHub
   skillhub publish skills/<category>/<skill-slug> --dry-run
   ```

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

## License

本项目采用 [MIT License](./LICENSE) 开源，欢迎 Star、Fork 与提交 PR 一起共建实用的工作与生活 Skills。
