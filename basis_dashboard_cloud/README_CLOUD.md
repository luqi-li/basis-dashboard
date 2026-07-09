# 区域基差数据平台：云部署版

本版本面向长期在线运行，主要变化：

- 支持 PostgreSQL（通过 `DATABASE_URL` 配置）。
- 页面与 API 均受登录会话保护。
- 支持 Docker 部署。
- 提供 Railway 和 Render 部署配置。
- 保留 Excel 批量导入、每日数据录入、时间筛选和多区域折线图。
- 首次连接空数据库时，会自动把 `sample_data/基差示例.xlsx` 导入数据库。

## 推荐生产环境变量

```text
DATABASE_URL=postgresql://...
ADMIN_USERNAME=你的管理员账号
ADMIN_PASSWORD=强密码
SECRET_KEY=长随机字符串
COOKIE_SECURE=true
```

随机生成 SECRET_KEY：

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Railway 部署

1. 把本项目推送到 GitHub 私有仓库。
2. Railway 新建项目并从该仓库部署服务。
3. 在同一项目中添加 PostgreSQL 数据库。
4. 将 PostgreSQL 提供的连接变量映射为 Web 服务的 `DATABASE_URL`。
5. 添加 `ADMIN_USERNAME`、`ADMIN_PASSWORD`、`SECRET_KEY`、`COOKIE_SECURE=true`。
6. 为 Web 服务生成公网域名，确认可访问。
7. 在 Public Networking 中添加你的自定义域名，并按提示修改 DNS。

## Render 部署

项目含 `render.yaml`，可用 Blueprint 方式部署 Web Service + PostgreSQL。部署前需要在平台中设置 `ADMIN_PASSWORD`。部署完成后绑定 Custom Domain，并按平台提示配置 DNS。

## 中国大陆访问场景

如果主要用户位于中国大陆且需要更稳定的国内访问体验，建议使用：

- 阿里云 ECS 或腾讯云 CVM
- PostgreSQL（可先同机 Docker，正式业务建议托管数据库）
- Nginx 反向代理
- HTTPS 证书
- 域名 DNS 解析

中国大陆服务器通过域名提供网站服务通常需要完成 ICP 备案；香港或海外节点不走中国大陆 ICP 备案流程，但中国大陆网络体验需要实测。
