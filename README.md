# QQ 用户黑名单

AstrBot 的 QQ 用户黑名单插件：在消息进入处理队列前拦截指定用户，同时覆盖私聊、群聊、命令、附件和忙碌时的追问。无需调用 LLM，无额外 Python 依赖。

## 安装

要求 AstrBot **4.29.1 或更新版本**，使用 OneBot v11 / NapCat（`aiocqhttp`）适配器。已在 AstrBot 4.29.1 验证，其他版本升级后请运行下方回归测试。

在 AstrBot WebUI 的插件管理中，选择从链接安装，填写：

```text
https://github.com/HosisoraLing/astrbot_plugin_user_blacklist
```

也可以在 AstrBot 根目录执行，然后重新加载插件或重启 AstrBot：

```bash
git clone https://github.com/HosisoraLing/astrbot_plugin_user_blacklist.git data/plugins/astrbot_plugin_user_blacklist
```

## 配置

在插件配置中编辑 `blocked_user_ids`，每项填写一个 QQ 号，保存后重新加载插件。默认列表为空，不会屏蔽任何人。

```json
{
  "blocked_user_ids": ["10001", "10002"]
}
```

以上为示例值，请替换为实际需要屏蔽的 QQ 号。名单按发送者 QQ 号匹配，与昵称、消息正文和群号无关，没有管理员豁免。

## 行为

- 名单中的用户在私聊和所有群聊中均无法触发命令、插件处理或 LLM 回复。
- 已拉黑用户在**同一会话**的滚动 5 分钟内发出 3 条明确 @ 机器人的消息时，直接回复 **“您已被拉黑”**，不经过 LLM。
- 每位用户在同一会话中每 5 分钟最多收到一次提示；提示后重新计数。
- 单条消息包含多个 @ 只计一次；计数窗口内重复上报相同消息 ID 不重复计数。
- @ 其他人、@ 全体成员和仅引用机器人的消息不计入提示次数；这些消息仍会被拦截。
- 没有进入黑名单的用户和其他平台正常处理，不会因 @ 次数多而自动拉黑。

提示计数与冷却时间保存在内存中，重启或重新加载插件后清零。黑名单由 AstrBot 的插件配置持久保存，仓库不包含实际用户配置。

## 实现与验证

插件加载时包装 `Platform.commit_event`，对全部 `aiocqhttp` 实例在入队前过滤，卸载时恢复原方法。这使拦截早于命令权限检查、群聊上下文收集和忙碌追问，与会话的插件启用列表无关。全局停用插件会解除拦截。

实现依赖 AstrBot 的核心入口；如果其他插件也修改此方法，需要检查加载、卸载顺序。升级 AstrBot 后应重新运行回归测试。

已安装插件的 Docker 环境：

```bash
docker exec astrbot python -m unittest discover -s /AstrBot/data/plugins/astrbot_plugin_user_blacklist/tests -v
```

源码部署时，在 AstrBot 根目录执行：

```bash
python -m unittest discover -s data/plugins/astrbot_plugin_user_blacklist/tests -v
```

测试覆盖真实 OneBot 适配器的私聊 / 群聊入队路径、普通用户放行、其他平台放行、插件卸载恢复、重复消息、5 分钟窗口、提示冷却和会话隔离。测试中的发送接口使用 mock，不会向 QQ 发送消息。

## 许可证

[MIT + NO CLAUDE（MITNC-1.0）](LICENSE)


此前按 MIT 发布的版本仍适用其原许可，见 [LICENSE.previous](LICENSE.previous)。
