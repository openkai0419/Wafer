title: 開発環境とデバッグ
lead: Wafer をソースコードから起動すると、テストを実行したり、ふだんの設定やデータベースと分けたデバッグ版でプラグインを試したりできます。
alias: 開発 デバッグ ソース 起動 テスト ログ

## ソースコードから起動する {#source data-alias="git clone GitHub setup.bat main.py 環境構築 venv インストール ソース"}

ソースコードは、Wafer のプログラムのもとになるファイルです。先に、[Git](https://git-scm.com/) と [Python 3.11](https://www.python.org/downloads/release/python-3119/) をインストールしておきます。

1. エクスプローラーで、ソースコードを置くフォルダ（例：**D:\dev**）を開く
2. アドレスバーに **powershell** と入力し、Enter キーを押す

    そのフォルダで PowerShell が開きます。

3. PowerShell で、次のコマンドを実行する

        git clone https://github.com/openkai0419/Wafer.git
        cd Wafer
        .\setup.bat

    **Wafer** フォルダができ、必要なライブラリが、その中の **.venv** フォルダにインストールされます。テストに使うブラウザもダウンロードされます。

4. ふだんの Wafer を、[メニュー](menu.md)の [**Process › Quit All**](commands-process.md#win.close_all) で終了する

    ※ ソースコードから起動した Wafer も、ふだんの Wafer と同じ設定とデータベースを使います。設定やデータベースを分けるには、下の「デバッグ版で動かす」のとおりに起動します。

5. 「[プラグインの作成](dev-plugin.md)」で作った **my_plugin** フォルダを、手順 3 でできた **Wafer** フォルダの中の **extensions** フォルダへコピーする
6. PowerShell で、次のコマンドを実行する

        .venv\Scripts\python.exe main.py

Wafer が起動します。

※ 拡張機能は、Wafer のフォルダごとにインストールします。画像や動画を表示するには、ソースコードから起動した Wafer でも [image](extension-image.md) や [video](extension-video.md) をインストールします。くわしくは「[拡張機能のインストール](extensions.md)」をご覧ください。

## デバッグ版で動かす {#profile data-alias="--profile debug プロファイル 試す 分ける 別のデータ 安全"}

起動するコマンドに **--profile debug-名前** を付けると、設定とデータベースを別に持つデバッグ版が起動します。ふだんの Wafer と同時に動かせます。名前には、半角の英数字と `-`・`_` を使えます。

デバッグ版では、拡張機能をインストールできません。使う拡張機能は、先に、ソースコードから起動した Wafer でインストールしておきます。

1. 試すためのフォルダ（例：**D:\WaferTest**）を作る
2. そのフォルダに、画像や動画をコピーする
3. エクスプローラーで、ソースコードの **Wafer** フォルダ（例：**D:\dev\Wafer**）を開く
4. アドレスバーに **powershell** と入力し、Enter キーを押す
5. PowerShell で、次のコマンドを実行する

        $env:WAFER_DEBUG_SAMPLE_ROOT = "D:\WaferTest"
        .venv\Scripts\python.exe main.py --profile debug-test

    タイトルに **[debug-test]** と付いたウィンドウが表示されます。

    ※ 1 行目の設定は、PowerShell を閉じると消えます。次に起動するときも、2 行とも実行します。

6. 試すためのフォルダを追加する

    ※ 追加のしかたについて、くわしくは「[フォルダの追加](folders.md#add)」をご覧ください。

    ※ デバッグ版に追加できるのは、手順 5 で指定したフォルダと、その中のフォルダだけです。

※ デバッグ版の設定とデータベースは **%LOCALAPPDATA%\Wafer-debug\debug-test** に入っています。はじめからやり直すときは、デバッグ版を終了してから、このフォルダを消します。

※ デバッグ版では、間違って大事なファイルを変えないように、Wafer の操作でのファイルのコピー・移動・名前の変更・削除と、フォルダの作成はできません。自分のコードで直接行う削除などは止まりません。

## ログを見る {#log data-alias="Log Panel ログ DEBUG INFO WARNING ERROR AppLogger 出力 print WAFER_DEV"}

[メニュー](menu.md)の [**Panel › Log**](commands-panel.md#panel.toggle_log) を選択すると、[Log Panel](panel-log.md) に、Wafer のログが表示されます。

プラグインからログに書くには、`AppLogger` を使います。次の例は、「[プラグインの作成](dev-plugin.md)」の `show_total_size` に、選択したファイルのパスを書く行を足したものです。`show_total_size` の続きは、もとのコードのままです。

```python
from wafer.core.logs import AppLogger


def show_total_size(ctx):
    files = ctx.sources()
    AppLogger.info(f"Selected: {files}")
```

| 関数 | 使うとき |
|---|---|
| `AppLogger.debug()` | 途中の値などを確かめる。デバッグ版では書かれ、ふだんの Wafer では書かれない |
| `AppLogger.info()` | あとから知りたい出来事を残す |
| `AppLogger.warning()` | 失敗したが、続けられる |
| `AppLogger.error()` | 失敗して、続けられない |

※ Log Panel を表示する前のログは、プラグインを読み込めなかったときのエラーなど、この Viewer の WARNING・ERROR・CRITICAL だけが表示されます。ほかのログも見るには、Log Panel を表示してから、コマンドを選択します。起動したときのすべてのログは、**%LOCALAPPDATA%\Wafer\\.log** フォルダのファイルで見ます。デバッグ版では **%LOCALAPPDATA%\Wafer-debug\debug-test\\.log** です。

`Notifier.info()` で表示したお知らせも、ログに残ります。次の画像は、**Show Total Size** を選択したあとの Log Panel です。

![Log Panel に、プラグインが Notifier.info() で出したお知らせが残っているところ](dev_log)

## テストを実行する {#test data-alias="pytest テスト 自動テスト 確認 tests-unit scripts/test.py 流す"}

テストを書いておくと、Wafer を起動しなくても、コードが正しく動くかを確かめられます。ここでは、「[プラグインの作成](dev-plugin.md)」の **my_plugin** に、1 MB のファイルを 1 つ選択したときのお知らせを確かめます。

1. **Wafer** フォルダの中の **extensions** フォルダに、**my_plugin** フォルダがあることを確かめる
2. **Wafer** フォルダの中に **tests-unit\extensions\my_plugin** フォルダを作る
3. その中に、下のコードを **test_commands.py** という名前で保存する
4. **Wafer** フォルダで開いた PowerShell で、次のコマンドを実行する

        .venv\Scripts\python.exe -m pytest tests-unit/extensions/my_plugin

    **1 passed** と表示されれば成功です。

```python
from types import SimpleNamespace

from extensions.my_plugin import commands


def test_total_size(tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr(commands.Notifier, "info", shown.append)
    file = tmp_path / "a.bin"
    file.write_bytes(b"0" * 1024 * 1024)
    commands.show_total_size(SimpleNamespace(sources=lambda: [str(file)]))
    assert shown == ["1 files, 1.0 MB"]
```
