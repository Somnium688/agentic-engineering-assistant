# 多轮会话与 SQLite Checkpoint

```mermaid
flowchart TD
    A[首次输入] --> B[create_session_state]
    B --> C[run_diagnosis]
    C --> D[append_assistant_turn]
    D --> E[save_session_state]
    E --> F[(sessions 表: 每 session 一行)]
    F --> G[Streamlit 最近会话列表]
    G -->|用户点击恢复| H[load_session_state]
    H --> I[ensure_session_fields]
    I --> J[resume_diagnosis]
    J --> K[merge_user_turn]
    K --> C
```

## 会话 State

会话使用 `session_id`、`turn_id`、`turn_index`、`messages`、当前输入，并累计症状、环境、缺失信息、已确认事实、已排除原因和用户操作。澄清问题存为 `pending_question`；用户下一次输入会显式回答并开启新 turn/run。

## 持久化与恢复

默认 SQLite 路径是 `outputs/sessions/sessions.db`。`sessions` 表以 `session_id` 为主键，保存最新 run ID、turn index、State schema、完整 JSON State 与时间戳；再次保存同一 session 会 upsert 最新 State。

Streamlit 显示最近 20 个会话，用户可以恢复或删除。恢复时先校验 schema，再为旧 State 补齐当前会话字段，然后合并新输入并运行下一轮。未来 schema 会被明确拒绝，加载/运行失败不会伪造成功 checkpoint。

当前没有自动恢复上次会话、每轮历史 checkpoint、分布式数据库、多用户权限或增强型并发锁。
