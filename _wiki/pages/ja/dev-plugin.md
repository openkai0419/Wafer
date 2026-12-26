title: プラグインの作成
lead: Python のファイルを 1 つ置くだけで、Wafer に機能を足せます。選択したファイルの合計サイズを表示するコマンドを作りながら、作りかたを説明します。
alias: 自作 作り方 開発 Python 拡張機能を作る プラグインを作る

## 拡張機能のフォルダを作る {#folder data-alias="extensions フォルダ 置き場所 my_plugin 自作 追加"}

拡張機能は 1 つのフォルダで、プラグインはその中の Python のファイルに書きます。

1. **Wafer.exe** があるフォルダを開く
2. その中の **extensions** フォルダを開く

    image や video など、Wafer に付属する拡張機能のフォルダが並んでいます。

3. **my_plugin** という名前のフォルダを作る

    フォルダの名前が、そのまま拡張機能の名前になります。

※ [Update Panel](panel-update.md) で Wafer を更新しても、自分で作ったフォルダは消えません。新しい版の ZIP ファイルを新しいフォルダに展開したときは、自分で作ったフォルダを、その中の **extensions** にコピーします。

## プラグインを書く {#write data-alias="コード commands.py CommandPlugin MenuGroup CommandMeta NAME DEFAULT_ENABLED ctx sources Notifier サンプル"}

1. メモ帳などで、新しいファイルを開く
2. 下のコードを貼り付ける
3. **my_plugin** フォルダに、**commands.py** という名前で保存する

    ※ メモ帳では、保存の画面の **ファイルの種類** で **すべてのファイル** を選択します。選択しないと、名前が **commands.py.txt** になることがあります。

    ※ 文字コード（エンコード）は UTF-8 にします。

```python
import os

from wafer.plugin import CommandMeta, MenuGroup, MenuPath, Notifier


def show_total_size(ctx):
    files = ctx.sources()
    if not files:
        Notifier.info("No files selected")
        return
    total = sum(os.path.getsize(file) for file in files)
    Notifier.info(f"{len(files)} files, {total / 1024 / 1024:.1f} MB")


class MyCommands(MenuGroup):
    NAME = MenuPath.SELECTION
    DEFAULT_ENABLED = True

    @classmethod
    def commands(cls):
        return [
            CommandMeta(
                path="My Plugin/my_plugin.total_size",
                display="Show Total Size",
                func=show_total_size,
            ),
        ]
```

| コード | 意味 |
|---|---|
| `MenuGroup` | メニューにコマンドを足すプラグインの、もとになるクラス。これを継承したクラスが [CommandPlugin](kind-command.md) になる |
| `NAME` | コマンドを足すメニュー。`MenuPath.SELECTION` は [**Selection**](commands-selection.md)、`MenuPath.FILE` は [**File**](commands-file.md) |
| `DEFAULT_ENABLED` | `True` にすると、初期設定がオンになる |
| `path` | `/` の前がサブメニューの名前、後ろがコマンドの id。id は、ほかのコマンドと重ならない名前にする |
| `display` | メニューに表示される名前 |
| `func` | コマンドを選択したときに実行される関数。`ctx` には、選択したファイルなど、選択したときの情報が入る |
| `ctx.sources()` | 選択したファイルのパスのリスト |
| `Notifier.info()` | 画面に短いお知らせを数秒間表示し、ログにも残す |

## Wafer で動かす {#run data-alias="再起動 Restart All 実行 試す 確認 反映"}

1. [メニュー](menu.md)の [**Process › Restart All**](commands-process.md#win.restart_all) を選択する

    Wafer が再起動し、プラグインが読み込まれます。

2. [GridViewer Panel](panel-grid.md) でファイルを選択する

    ※ Ctrl + クリックで、複数のファイルを選択できます。

3. 選択したファイルを右クリックする
4. メニューの **Selection** から **My Plugin** の **Show Total Size** を選択する

    ※ 左上のメニューボタンから選択すると、ファイルが渡されず、**No files selected** と表示されます。

選択したファイルの数と合計サイズが表示されます。

※ コードを書き直したときも、**Process › Restart All** で反映されます。

![ファイルを 3 つ選択して右クリックし、メニューの Selection › My Plugin › Show Total Size を選択すると、ファイルの数と合計サイズが表示されるところ](dev_plugin)

## 動かないとき {#trouble data-alias="エラー 表示されない 出ない 読み込まれない 失敗 Failed to import 原因 ログ トラブル"}

コマンドがメニューに無いときは、[メニュー](menu.md)の [**Widgets › Plugin Manager**](commands-widgets.md#setting.plugin_manager) を選択し、[Plugin Manager Panel](panel-plugin-manager.md) の **my_plugin** のカードを確かめます。

| Plugin Manager Panel の表示 | 原因と直しかた |
|---|---|
| **my_plugin** のカードが無い | フォルダの場所が違う。動かしている Wafer の **extensions** フォルダに置く |
| **Command** の行のチェックが外れている | `DEFAULT_ENABLED = True` が無い。書き足すか、チェックを付けて **Save**・**Restart** をクリックする |
| カードはあるが、**Command** の行が無い | コードの間違いで読み込めていない、ファイルの名前が **commands.py.txt** になっている、`NAME` が無い、のどれか |
| **Command** の行にチェックが付いている | `def commands` の中に間違いがある |

コマンドを選択して **Failed to run "Show Total Size"** と表示されたときは、`show_total_size` の中でエラーが起きています。コードの間違いやエラーの内容は、ログファイルで確かめます。[Log Panel](panel-log.md) にも、同じ内容が表示されます。

1. エクスプローラーのアドレスバーに **%LOCALAPPDATA%\Wafer\\.log** と入力する
2. Enter キーを押す
3. 名前が **viewer** で始まるファイルのうち、いちばん新しいものをメモ帳で開く

    ※ Wafer を起動し直すと、ログファイルは新しくなり、古いものは消えていきます。コマンドのエラーは、Wafer を起動し直す前に確かめます。くわしくは「[フィードバック・不具合の報告](feedback.md#logs)」をご覧ください。

4. **Failed to** を検索する

間違いの内容が見つかります。次の例は、1 行目が、コードの 6 行目の最後に `:` が無いとき、2 行目が、コマンドの中でエラーが起きたときのものです。2 行目のときは、その下にエラーの内容が続きます。

```text
[PluginLoader] Failed to import: _plugins_my_plugin.commands (expected ':' (commands.py, line 6))
Failed to run "Show Total Size" — my_plugin.total_size
```

コマンドがメニューに無く、**Failed to** も見つからないときは、ファイルの名前と `NAME` を確かめます。

※ ファイルの名前の終わりの **.txt** は、エクスプローラーの **表示 › 表示 › ファイル名拡張子** をオンにすると見えます。

途中の値を確かめるには、ログに書きます。くわしくは「[開発環境とデバッグ](dev-debug.md#log)」をご覧ください。

## 拡張機能のフォルダに置くファイル {#files data-alias="README requirements.txt ライブラリ 依存 説明 アンダースコア 分割 モジュール"}

| ファイル | 使われ方 |
|---|---|
| **〇〇.py** | Wafer の起動時にすべて読み込まれる。1 つのファイルに、いくつプラグインを書いてもよい |
| **_〇〇.py**（`_` で始まる） | 起動時には読み込まれない。ほかのファイルと共有するコードを置き、`from ._helper import …` のように使う |
| **README.md** | はじめの段落が、Plugin Manager Panel のカードに説明として表示される |
| **requirements.txt** | 使うライブラリを 1 行に 1 つ書く。Plugin Manager Panel のカードに **Install** が表示される |

※ **requirements.txt** を置いた拡張機能は、**Install** と **Restart** をクリックしてインストールするまで読み込まれません。**requirements.txt** を書き換えたときも、もう一度インストールします。くわしくは「[拡張機能のインストール](extensions.md#install)」をご覧ください。

## ほかの種類のプラグインを作る {#kinds data-alias="種類 基底クラス 継承 メソッド 見本 サンプル Collector Viewer Panel Filter BasePanelPlugin BaseCollectorPlugin"}

どの種類も、もとになるクラスを継承し、`NAME` と `DEFAULT_ENABLED`、決まったメソッドなどを書くところは同じです。作りたい種類の見本を開き、書きかたをまねるのが近道です。種類ごとに何が増えるかは、「[種類の一覧](kinds.md)」をご覧ください。

| 種類 | もとになるクラス | 書くもの | 見本 |
|---|---|---|---|
| [CollectorPlugin](kind-collector.md) | `BaseCollectorPlugin` | `process` | [color](https://github.com/openkai0419/Wafer/blob/main/extensions/color/collector.py) |
| [ParserPlugin](kind-parser.md) | `BaseParserPlugin` | `TRIGGER_KEYS`・`process` | [mapping](https://github.com/openkai0419/Wafer/blob/main/extensions/mapping/parser.py) |
| [LoaderPlugin](kind-imageloader.md) | `BaseImageLoader` | `load`・`load_qimage` | [image](https://github.com/openkai0419/Wafer/blob/main/extensions/image/loader.py) |
| [GridPlugin](kind-grid.md) | `WidgetGridPlugin` | `render` | [video](https://github.com/openkai0419/Wafer/blob/main/extensions/video/grid.py) |
| [ViewerPlugin](kind-viewer.md) | `WidgetViewerPlugin` | `render` | [video](https://github.com/openkai0419/Wafer/blob/main/extensions/video/viewer.py) |
| [OverlayPlugin](kind-grid_overlay.md) | `BaseBadgeOverlayPlugin` | `KEY_PREFIX`・`badge_for_value` | [組み込みの Mark](https://github.com/openkai0419/Wafer/blob/main/wafer/builtins/mark/overlay.py) |
| [LayoutPlugin](kind-layout.md) | `BaseLayoutPlugin` | `create_calculator` | [Spiral](https://github.com/openkai0419/Wafer/blob/main/extensions/additional_layout/spiral.py) |
| [FilterPlugin](kind-filter.md) | `BaseFilterPlugin` | `create_widget`・`read_params`・`write_params`・`build_file_query` | [color](https://github.com/openkai0419/Wafer/blob/main/extensions/color/filter.py) |
| [SortPlugin](kind-sort.md) | `BaseSortPlugin` | `sort_rows` | [組み込みのソート](https://github.com/openkai0419/Wafer/blob/main/wafer/builtins/sorts.py) |
| [CommandPlugin](kind-command.md) | `MenuGroup` | `commands` | [zip](https://github.com/openkai0419/Wafer/blob/main/extensions/zip/commands.py) |
| [DataPlugin](kind-key_value_panel.md) | `BaseKeyValuePanelPlugin` | `create_card`・`update_data` | [color](https://github.com/openkai0419/Wafer/blob/main/extensions/color/panel.py) |
| [RenamePlugin](kind-rename_source.md) | `BaseRenameSourcePlugin` | `evaluate` | [組み込みの部品](https://github.com/openkai0419/Wafer/blob/main/wafer/builtins/rename_sources.py) |
| [PanelPlugin](kind-panel.md) | `BasePanelPlugin` | `create_widget` | [mapping](https://github.com/openkai0419/Wafer/blob/main/extensions/mapping/panel.py) |

※ CommandPlugin のほかの種類では、`NAME` はプラグインの名前です。同じ種類のほかのプラグインと重ならない名前にします。重なると、もとのプラグインが使われなくなることがあります。

※ もとになるクラスは、どれも `wafer.plugin` から import できます。

※ 収集のときのエラーは、CollectorPlugin は名前が **collector**、ParserPlugin は **parser** で始まるログファイルに残ります。

※ 作ったプラグインを、ふだんの設定やデータベースと分けて試すには、デバッグ版を使います。くわしくは「[開発環境とデバッグ](dev-debug.md)」をご覧ください。
