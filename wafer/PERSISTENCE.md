# 永続化レイヤの使い分け

wafer の永続化クラスは「**スコープ**」と「**用途**」の 2 軸で整理されています。
新しい設定値を追加するときは、まず以下の決定木で保存先を決めてください。

## 決定木

```
保存したいデータは…

├─ 1 つの DB に紐づく？  (例: そのDBの parent_folders / ignore_folders)
│   └─ → SettingDB                    (per-DB / SQLite)
│
├─ 1 つのプラグインに閉じる？  (例: WD14 の閾値、ExifTool のブラックリスト)
│   ├─ ユーザーが明示的に保存ボタンで決める設定値？
│   │   └─ → PluginConfig             (per-plugin global / viewer_plugins.ini)
│   │       (収集器に通知が必要なら save_and_notify)
│   └─ 単に「最後の見た目」を覚えるだけ？  (例: パネル内スプリッタ位置、展開状態)
│       └─ → BasePanelPlugin.save_ui_state / restore_ui_state
│           (= StateStore 経由で WindowSlot に格納)
│
├─ コマンドの引数を覚えたい？  (例: rename ダイアログで最後に使ったパターン)
│   └─ → CommandOptionStore           (global / command_options.json)
│
├─ 個別ダイアログのジオメトリ？
│   └─ → DialogLayoutStore            (global / dialog_layout.ini)
│
├─ ウィンドウ単位で違う UI 状態？  (例: フォルダツリーの展開, 検索バー, ズーム)
│   └─ → StateStore.register(...)     (in-memory)
│       → 自動的に WorkspaceStore の WindowSlot に集約される
│
└─ アプリ全体で 1 つの値？  (例: 言語、テーマ、サムネイルサイズ)
    └─ → app_settings (= SettingManager) (global / viewer_settings.ini)
```

## クラス早見表

| クラス | バックエンド | スコープ | 真のオーナー |
|---|---|---|---|
| `SettingManager` (`app_settings`) | INI | App 全体 | アプリ |
| `WorkspaceStore` | JSON | Workspace (複数 WindowSlot) | ワークスペース |
| `StateStore` | (in-memory) | Window | 各コンポーネント。WorkspaceStore に集約 |
| `PluginConfig` | INI section | Plugin (global) | 個別プラグイン |
| `PluginSettings` | INI | App 全体 | プラグインローダ |
| `SettingDB` | SQLite | DB ごと | 個別 DB |
| `CommandOptionStore` | JSON | App 全体 | コマンドシステム |
| `DialogLayoutStore` | INI | Dialog ごと | 個別ダイアログ |
| `WebUISettings` | INI（`webui_settings.ini`） | App 全体 | WebUI サーバー（host / port / allowed_hosts / サムネイルのディスク上限。Qt 非依存で headless からも読む） |
| `core/db/cache_limit.py` | INI（`cache_settings.ini`） | App 全体 | DB キャッシュのプロセス上限（Qt 非依存。Indexer・worker・WebUI からも読む。各プロセスが最初の接続で 1 回だけ読むので、変更は再起動で反映） |

## よくある間違い

- **「最後に開いた DB」を `app_settings` に書かない。** WindowSlot ごとに違うため、`WorkspaceStore.get_last_used_database_name()` から取る。
- **右クリックメニュー（Open with Wafer）のオン・オフを `app_settings` に書かない。** レジストリのキー（`HKCU\Software\Classes\*\shell\Wafer`）そのものが記録（`core/platform/explorer_menu.py`）。
- **「どの Workspace が開いているか」「起動して最初のウィンドウか」を `workspace.json` に書いて判定しない。** 真実は `.temp/workspaces/<slot_id>.lock` の OS ファイルロック（`core/platform/workspace_lock.py`。`WorkspaceStore.open_slot_ids()`）。プロセスが落ちれば OS がロックを外すので古い記録が残らない（過去バグ：記録した `active_slot_ids` が Quit All や Tray の強制終了で残り、次の起動で更新確認が出なかった）。最初のウィンドウかは claim の時に他の Workspace のロックが無いかで決める（`WorkspaceLock.first_window`）。`workspace.json` に書くのは Preset・各ウィンドウの状態・次に開くもの（`restore_slot_ids` / `restore_webui`）だけ。
- **プラグイン設定を `app_settings` に書かない。** プラグインごとに `PluginConfig` を用意する（wd14 / florence / exiftool が参考実装）。例外は、開いている全 Viewer へすぐ反映したい Viewer 専用の値で、`<拡張名>/キー` で `app_settings` に置いて `key_changed` で受ける（color のパレット数、animated のキャッシュ上限）。
- **`StateStore` は永続化しない。** 自分で JSON を書こうとしないこと。`WindowSlot` に渡すだけのインメモリレジストリ。
- **`action_group` の「現在チェックされている項目」を保持しない。** 状態は UI/データ側が真実で、コマンドの `checked` リゾルバ経由で都度問い合わせる。
- **パネルの「設定値」と「UI 状態」を混ぜない。**
  - 設定値（収集器に渡したい、blacklist 等） → `PluginConfig.save_and_notify(...)`
  - UI 状態（スプリッタ・展開・スクロール） → `BasePanelPlugin.save_ui_state / restore_ui_state`
  - `BasePanelPlugin.plugin_config` 属性で「このパネルが所有する PluginConfig」を宣言できる（任意）。

## 参考実装

- パネル設定: [extensions/wd14/panel.py](../extensions/wd14/panel.py), [extensions/florence/panel.py](../extensions/florence/panel.py), [extensions/exiftool/panel.py](../extensions/exiftool/panel.py)
- グリッド/ビューワの UI 状態: [extensions/video/grid.py](../extensions/video/grid.py), [extensions/video/viewer.py](../extensions/video/viewer.py)
- コンポーネントの window-scoped 状態登録: [wafer/app/viewer/mainwindow.py](app/viewer/mainwindow.py) の `_register_*_states`
