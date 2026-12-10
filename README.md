# 我的奋斗 · bigger

HA 加载项形式的力量训练记录 App。做成和 wger 类似的闭环：**编计划 → 开练 → 逐组记录 → 看统计**，
数据全在自己家里（SQLite 落在 HA 的 `/data`），不连任何外部服务。

技术栈沿用「过期啦」和「食记」那套：aiohttp + SQLite 后端，Vue 3 + TS + Vite PWA 前端，
一个容器同时出接口和页面，走 Supervisor ingress 嵌进 HA 侧栏。

---

## 1. 能做什么

| 模块 | 内容 |
| --- | --- |
| 今日 | 本周训练进度环、连续天数、最近体重、直接开工（按计划某一天或空白训练）、未结束训练提醒 |
| 计划 | 多套计划，每套若干个训练日，每天若干动作（组数 / 次数 / 重量 / 休息秒数） |
| 训练 | 逐组填重量和次数，勾完成，自动休息倒计时，训练中增删动作和组，结束写备注 |
| 记录 | 按月分组的训练历史，点进去看每一组，可删除 |
| 统计 | 4/12/26 周窗口：训练次数、总容量、总组数、平均时长、每日容量柱图、肌群组数分布、个人纪录（含估算 1RM） |
| 身体 | 体重 / 体脂 / 腰围 / 胸围 / 臂围 / 腿围，体重趋势折线图，按日期覆盖写入 |
| 动作库 | 预置 39 个常见动作（胸背腿肩臂核心），可增删改，自带搜索与肌群筛选 |
| 备份 | 全量导出 JSON / 导入覆盖 |
| HA | 自动推送 5 个传感器：本周训练次数、连续天数、最近体重、上次训练、累计训练 |

---

## 2. 目录结构

```
bigger/
├── config.yaml            HA 加载项元数据（端口、ingress、options）
├── Dockerfile             单容器：python:3.13-slim + 后端 + 前端产物
├── .env.example           本地开发的环境变量样例
├── scripts/
│   ├── dev.mjs            一条命令同时起后端和 Vite
│   └── pack-addon.sh      打成可丢进 /addons 的干净目录
├── backend/
│   ├── app.py             aiohttp 应用装配：中间件、静态托管、ingress 前缀
│   ├── config.py          环境变量 / options.json → 只读配置
│   ├── db.py              SQLite 连接、WAL、建表与增量迁移
│   ├── repository.py      纯 SQL，不掺业务判断
│   ├── service.py         业务规则、校验、汇总口径
│   ├── routes.py          HTTP 层：只做入参解析和错误映射
│   ├── ha_bridge.py       推 sensor.bigger_* 到 HA Core
│   └── errors.py          AppError → JSON 错误体
└── frontend/
    ├── src/style.css      设计系统（浅/深两套变量 + 公共组件类）
    ├── src/api/client.ts  带 ingress 前缀的 fetch 封装
    ├── src/utils/base.ts  ingress 前缀解析
    ├── src/components/    SideRail / TabBar / AppSheet / ExercisePicker
    └── src/views/         Home / Routines / RoutineEdit / Session / History / Stats / Body / Exercises / Settings
```

后端分层是硬的：**routes 不写 SQL，repository 不做判断，service 不碰 HTTP**。
加功能时按这个顺序动，别把逻辑漏到别的层。

---

## 3. 本地跑起来

需要 Node 18+、Python 3.11+。

```bash
# 后端
cd backend
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt      # Windows
# .venv/bin/pip install -r requirements.txt        # macOS / Linux
cd ..
node scripts/dev.mjs            # 后端 8102 + 前端 5174，两个一起起
```

打开 http://localhost:5174 。Vite 会把 `/api` 代理到 8102，前端不用改任何地址。

只想起一个：

```bash
node scripts/dev.mjs backend
node scripts/dev.mjs web
```

首次启动会自动建表并灌入 39 个预置动作，数据库落在 `backend/data/bigger.db`。
想重置就直接删这个文件（连带 `-wal` / `-shm`）。

---

## 4. 装到 Home Assistant

### 4.1 打包与部署

```bash
cd frontend && npm install && npm run build && cd ..
bash scripts/pack-addon.sh                       # 产出 .build/addon/
cd .build/addon && tar czf ../bigger.tgz . && cd ..
HA_HOST='admin@<HA 地址>' HA_PASS='<SSH 密码>' bash scripts/deploy-ha.sh .build/bigger.tgz
```

`deploy-ha.sh` 会做：传包 → 解到 `/addons/bigger` → `ha store reload`（刷本地仓库的可用版本）
→ `ha apps update local_bigger` → 重启 → 探活 → 打印版本与前端资源 hash。

**别漏了 `config.yaml` 的 `version` 递增**：版本号不变，`apps update` 直接回
`No update available`。只跑 `apps reload` 不行——它不会刷新本地仓库的版本缓存，
`version_latest` 会一直停在旧值。

手工装也可以：把 `.build/addon/` 整个复制到 HA 的 `/addons/bigger/`，然后在
「设置 → 加载项 → 加载项商店 → 右上角 ⋮ → 检查更新」，本地加载项里就会多出「我的奋斗」，安装启动即可。

> **两处实测坑（Supervisor 2026.12）**
> 1. 本地加载项的 slug 会被加前缀，装完叫 `local_bigger`，API 里要用这个名字。
> 2. `config.yaml` 里的 `ingress_panel: true` 在**安装时会被忽略**（`info` 返回 `false`，
>    侧栏不出现入口）。装完要在加载项详情页点开「在侧边栏显示」，或调
>    `POST /addons/local_bigger/options` 带 `{"ingress_panel": true}`。开关值会持久化。
> 3. SSH 加载项没有 sftp 子系统，`scp` 用不了；换 `tar.gz + base64` 从 stdin 灌进
>    `sudo tar -xzf - -C /addons/bigger`。

### 4.2 ingress 为什么能嵌进侧栏

要让页面在 HA 面板里打开、而不是弹新标签，四件事缺一不可：

1. `config.yaml` 里 `ingress: true`；
2. `config.yaml` 里 `ingress_port: 8102`（Supervisor 默认转发 8099，不写就 502）；
3. 前端 `vite.config.ts` 里 `base: './'`，资源走相对路径；
4. 后端按 `X-Ingress-Path` 把 `index.html` 里的 `<base href="/">` 换成 ingress 前缀，
   前端所有请求再经 `src/utils/base.ts` 补上同一前缀。

**不要写 `webui`**：Supervisor 一看到 `webui` 就把 `ingress_panel` 置 false，侧栏反而不出现入口。
直连 `http://<HA>:8102` 一直可用，只是加载项页面不给按钮。

### 4.3 端口

| 端口 | 用途 |
| --- | --- |
| 8102 | 应用本身（容器内和宿主机一致） |
| 8100 / 8101 | 已被「过期啦」「食记」占用，避开 |

改端口要同时动三处：`config.yaml` 的 `ports` + `ingress_port`、`Dockerfile` 的 `ENV PORT`、
`frontend/vite.config.ts` 的代理目标。

### 4.4 传感器

在加载项里跑时，`hassio_api` + `homeassistant_api` 会自动拿到 `SUPERVISOR_TOKEN`，
**不需要手填地址和令牌**。推送的实体：

| 实体 | 状态 | 关键属性 |
| --- | --- | --- |
| `sensor.bigger_week_workouts` | 本周训练次数 | 目标、本周容量 |
| `sensor.bigger_streak` | 连续训练天数 | — |
| `sensor.bigger_weight` | 最近体重 kg | 日期、较上次 |
| `sensor.bigger_last_training` | 距上次训练几天（0 = 今天练过） | 日期 |
| `sensor.bigger_total_sessions` | 累计训练次数 | 累计容量 |

纯 Docker 部署时在环境变量里给 `HA_URL` 和 `HA_TOKEN`（长期令牌）即可；两者缺一则整段推送静默跳过。

---

## 5. 接口一览

全部挂在 `/api` 下，请求和响应都是 JSON，出错统一返回 `{"error": "..."}`。

```
GET    /health                      健康检查（watchdog 用）
GET    /ready                       DB 可用性

GET    /api/exercises?q=&muscle=    动作库
POST   /api/exercises
PATCH  /api/exercises/{id}
DELETE /api/exercises/{id}          被计划或记录引用时拒绝删除

GET    /api/routines                计划列表（带训练日和动作数）
POST   /api/routines                新建（days 里可一次性带动作）
GET    /api/routines/{id}           计划详情
PUT    /api/routines/{id}           覆盖式更新
DELETE /api/routines/{id}

GET    /api/sessions?limit=         训练历史
POST   /api/sessions                {day_id} 按计划开练，不传 day_id 则空白训练
GET    /api/sessions/active         当前未结束的训练
GET    /api/sessions/{id}           详情（动作分组 + 每组）
POST   /api/sessions/{id}/finish    结束，可带 note
POST   /api/sessions/{id}/exercises 训练中加动作
POST   /api/sessions/{id}/sets      加一组
PATCH  /api/sessions/{id}/sets/{sid} 改重量 / 次数 / 完成状态
DELETE /api/sessions/{id}/sets/{sid}

GET    /api/body                    身体数据（倒序）
POST   /api/body                    按 day 覆盖写入
GET    /api/stats                   今日页和设置页用的汇总
GET    /api/stats/report?days=84    统计页报表
GET    /api/export                  全量导出
POST   /api/import                  全量导入（覆盖）
```

口径说明：**容量 = 重量 × 次数**，只统计已勾完成的组；**有效组** 指次数 > 0 的组；
连续天数按「有训练的自然日」连续计算，中断一天即清零。

---

## 6. 数据与备份

- 数据库：加载项内 `/data/bigger.db`（HA 的加载项数据卷，升级加载项不会丢）。
- 备份：设置页「导出备份」下载一个 JSON，含动作库、计划、训练记录、身体数据；
  「导入备份」是覆盖式，会先清空现有数据。
- 升级加载项前想更稳，直接把 `/data/bigger.db` 拷出来。

---

## 7. 改代码前必读

### 视觉：浅色 + 深色两套，跟随系统

`style.css` 顶部是**浅色**的变量值，`@media (prefers-color-scheme: dark)` 里覆盖同名变量成深色。
一套变量名，两套值，页面代码完全不用判断主题。

- **只写变量，不写色值**。新增组件时先想清楚它在浅色下长什么样——浅色用的是
  `--bg #f2f2f7 / --surface #fff`，深色是 `--bg #000 / --surface #1c1c1e`。
- 两套里**分层方式不同**：浅色靠极淡投影（`--shadow-card`），深色靠卡片顶部 0.5px 高光
  （`--hairline`）。所以别在组件里手写 `box-shadow` 做分层。
- 有几组值两套必须不一样，已经单列成变量，别再用写死的值代替：
  `--seg-active` / `--seg-shadow`（分段控件选中块）、`--overlay`（遮罩）、
  `--shadow-sheet`（底部弹层投影）、`--glass`（悬浮条底色，近乎实底）。
- 深色值不是把浅色反相：纯黑底上的 `#007aff` 会发闷，深色统一用提亮一档的系统色。
- 组件自己的样式写在 `.vue` 的 `<style scoped>`，公共件才进 `style.css`。

### 布局：三档断点

| 宽度 | 形态 |
| --- | --- |
| < 720（手机） | 一条 560 上限的列 + **离底 12px 的悬浮胶囊导航** |
| 720–999（平板） | 同一形态，列放宽到 720、边距加大、胶囊加到 480 宽 |
| ≥ 1000（桌面） | **左侧常驻导航栏（264）** + 内容列（上限 760），底部胶囊隐藏 |

- 桌面的导航在 `components/SideRail.vue`，手机的在 `components/TabBar.vue`。
  **加一级入口要改两处**（外加 `router/index.ts`）。侧栏用 CSS 隐藏，不是 `v-if`。
- 桌面覆盖样式统一收在 `style.css` **文件末尾**那块 `@media (min-width: 1000px)`：
  `.tabbar` / `.fab` / `.toast` 的基础样式都定义在中段，写在前面会被它们反过来覆盖。
- 表单页（`meta.hideTab`）不渲染侧栏，所以 `.app-shell:not(:has(.app-rail))` 会把左边距归零，
  否则表单会整块偏右。
- 底部弹层用 Teleport 挂到 body，桌面要按内容列居中就得选 `body:has(.app-rail) .sheet`——
  写在 `.app-shell` 底下匹配不到。

### 其它约定

- 后端加一个字段：`db.py` 的 `_MIGRATIONS` 里追加一条 `(表, 列, 定义)`，启动时会自动 `ALTER TABLE`，
  不要改已有建表语句——线上库已经建过表了，改语句不会生效。
- 新增页面：`views/` 加文件 → `router/index.ts` 加路由 → 需要进导航再改 `TabBar.vue` 的 `tabs`
  和 `SideRail.vue` 的 `tabs`。
- 列表页的分组标题必须和它那一组列表在**同一个循环**里，拆成两个 `v-for` 会把所有标题先排出来
  （记录页踩过）。

---

## 8. 常见问题

**面板打开白屏**
八成是 `base` 或 `<base href>` 没跟着 ingress 走。查浏览器控制台里资源请求的路径前缀，
应该是 `/api/hassio_ingress/<token>/assets/...`。

**502 Bad Gateway**
`ingress_port` 和实际监听端口不一致。容器里 `PORT=8102`，`config.yaml` 也要是 8102。

**传感器一直是 unknown / 不出现**
纯 Docker 部署时看 `HA_URL`、`HA_TOKEN` 是否都填了；加载项里看 `config.yaml` 是否有
`homeassistant_api: true`（少了会 401）。改完重启加载项，实体名是固定的 `sensor.bigger_*`，
HA 里不会因为重启变成 `_2`。

**训练中的休息倒计时不响**
计时是纯前端 `setInterval`，切后台会被系统节流。回到前台会按真实时间差重算，不会错，只是静默。

**导入备份后动作对不上**
导入是覆盖式，动作按 `id` 对应。用别的库改过再导入可能错位，建议整库替换而不是混用。
