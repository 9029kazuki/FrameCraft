# Open Source Checklist

以下项完成后，项目即可公开发布：

- [x] 添加 `README.md`
- [x] 添加 `LICENSE`
- [x] 添加 `.gitignore`
- [x] 添加 `requirements.txt`
- [x] 添加 `CONTRIBUTING.md`
- [x] 添加 `SECURITY.md`
- [x] 添加 Issue / PR 模板

## 发布前人工检查

- [ ] `README` 中的仓库地址替换为真实地址
- [ ] 将 `LICENSE` 中署名改为你的名字或组织
- [ ] 本机验证 `python main.py` 可启动
- [ ] 本机验证 `ffmpeg -version` 与 `ffprobe -version`
- [ ] 清理本地无关临时文件（可选）
- [ ] 创建 GitHub Release 并上传 `Remuxer.exe`

## 首次发布命令参考

```bash
git init
git add .
git commit -m "chore: prepare project for open-source release"
git branch -M main
git remote add origin <your-repo-url>
git push -u origin main
```
