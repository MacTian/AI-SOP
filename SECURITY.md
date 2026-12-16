# 安全策略

## 支持范围

安全修复默认面向最新正式 Release。旧版本或自行修改的分支需要自行回移修复。

## 报告安全问题

请通过 GitHub Security Advisories 私下报告：

https://github.com/MacTian/AI-SOP/security/advisories/new

不要在公开 Issue 中发布密码、Token、Cookie、利用细节、内网地址或生产画面。

报告内容应包含：

- 影响版本和部署方式
- 复现条件
- 最小脱敏证据
- 可能影响范围
- 建议的修复方向

## 不要提交的内容

- 真实管理员密码、`SOP_SECRET_KEY`、JWT 或设备 ACK Token
- 真实 PLC/MES 地址、凭据和网络拓扑
- 含人员面部、产线或客户信息的未授权截图和视频
- 来源不明的模型权重和数据集

## 安全边界

MQTT、Webhook 和 OPC UA/Modbus 桥接不是安全级联锁。涉及执行机构、人员安全
或质量放行时，必须由现场风险评估和独立安全回路覆盖。
