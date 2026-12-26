# 部署入口

从仓库根目录构建共享镜像，构建上下文由 [.dockerignore](../.dockerignore) 控制。容器内 [Nginx](images/nginx-container.conf) 和[安全响应头](images/security-headers.conf)随 Web 镜像交付。各主机反向代理的响应头仍按环境分别维护。

```bash
docker build -f deploy/images/Dockerfile.api -t yanshi-api:local .
docker build -f deploy/images/Dockerfile.web -t yanshi-web:local .
```

| 场景 | 配置与操作 |
| --- | --- |
| 阿里云 ECS | [手册](aliyun/README.md) · [Compose](aliyun/compose.yaml) · [CI 验收](aliyun/ci-smoke.sh) |
| Azure | [手册](azure/README.md) · [Compose](azure/compose.yaml) · [CI 验收](azure/ci-smoke.sh) |
| 自管主机 | [步骤](systemd/部署步骤.md) · [服务](systemd/yanshi.service) · [Nginx 示例](systemd/yanshi.nginx.conf) |

两个验收脚本面向临时 GitHub 执行器。发布前按[运行手册](../docs/operations/README.md)核对镜像摘要、环境变量、卷、备份与恢复结果。生产发布条件见[发布工作流](../.github/workflows/release-azure.yml)。
