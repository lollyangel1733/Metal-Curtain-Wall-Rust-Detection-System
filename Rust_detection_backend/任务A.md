# 开发人员 A 任务清单：认证与模型管理

## 1. 认证模块 (Authentication)
**目标**: 完善用户注册、登录及个人信息获取功能，确保安全性。

- [ ] **完善注册接口** (`POST /auth/register`)
    - [ ] 引入 `BCryptPasswordEncoder` 对密码进行加密存储。
    - [ ] 校验两次密码输入是否一致（虽然前端校验，后端也需兜底）。
    - [ ] 检查用户名是否已存在。
- [ ] **完善登录接口** (`POST /auth/login`)
    - [ ] 使用 BCrypt 校验密码。
    - [ ] 登录成功更新 `last_login_at` 字段。
- [ ] **获取用户信息** (`GET /auth/profile`)
    - [ ] 从 Security Context 或 JWT 中解析 UserId。
    - [ ] 查询数据库返回脱敏后的用户信息。
- [ ] **退出登录** (`POST /auth/logout`)
    - [ ] 实现基础响应即可（JWT 无状态，客户端丢弃 Token 即退出）。

## 2. 模型管理 (Models & Benchmarks)
**目标**: 提供前端所需的模型列表和性能数据。

- [ ] **创建 Service/Controller**
    - [ ] `SysAiModelService` / `SysAiModelServiceImpl`
    - [ ] `SysModelBenchmarkService` / `SysModelBenchmarkServiceImpl`
    - [ ] `ModelController`
- [ ] **获取模型列表** (`GET /models`)
    - [ ] 查询 `sys_ai_models` 表，仅返回 `is_active = 1` 的记录。
- [ ] **获取基准数据** (`GET /benchmarks`)
    - [ ] 查询 `sys_model_benchmarks` 表。
    - [ ] 关联查询对应的模型名称（如果需要）。

## 3. 基础设施
- [ ] 配置 `SecurityConfig` (或拦截器) 以放行 `/auth/**` 和 `/models`, `/benchmarks` 接口，拦截其他接口。
