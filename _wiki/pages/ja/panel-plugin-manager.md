title: Plugin Manager Panel
lead: 拡張機能をインストールし、プラグインのオン・オフや、使われる順番を変更します。

## Plugin Manager Panel の画面 {#screen data-alias="画面 見かた 表示 開く Extensions カード Collectors Order Tab Restart Save Revert 拡張機能 プラグイン"}

[メニュー](menu.md)の [**Widgets › Plugin Manager**](commands-widgets.md#setting.plugin_manager) を選択すると表示されます。

- 拡張機能のカード（1）：1 枚が 1 つの拡張機能です。中の行は、その拡張機能に含まれるプラグインです。
- **Collectors** Tab・**Order** Tab（2）：**Collectors** Tab では、情報の収集に使うプラグインを、データベースごとに選択します。**Order** Tab では、プラグインの順番を変更します。
- **Restart**・**Save**・**Revert**（3）：Wafer の再起動、変更の保存、変更の取り消しです。

※ 拡張機能をインストールする手順と、プラグインをオン・オフする手順について、くわしくは「[拡張機能のインストール](extensions.md)」をご覧ください。

※ プラグインの種類について、くわしくは「[種類の一覧](kinds.md)」をご覧ください。

![Plugin Manager Panel。拡張機能のカード（1）、Collectors Tab と Order Tab（2）、Restart・Save・Revert（3）](pm_screen)

## 拡張機能のカードの見かた {#card data-alias="カード ★ HEAVY 推奨 Install Setup Installed No Dependencies Retry Restart Required ボタン 状態 失敗 README Requires Open チェック Open Wiki ヘルプ はてな ?"}

| 表示 | 意味 |
|---|---|
| ★ | 推奨の拡張機能 |
| 名前の左の、三角に「!」のアイコン | グラフィックボード（GPU）に大きな負荷がかかり、インストールに時間がかかる拡張機能。カーソルを合わせると、英語の説明が表示される |
| 名前の左の、四角から矢印が出たアイコン | Wafer に付属していない拡張機能 |
| 名前の右の、丸に「?」のアイコン（**Open Wiki**） | クリックすると、この wiki の、その拡張機能かプラグインの説明をブラウザで開く。Wafer に付属していない拡張機能には表示されない |
| ▶ **README.md** | クリックすると、拡張機能の説明が表示される |
| **Grid**・**Viewer** などの色付きのラベル | プラグインの[種類](kinds.md)。**Viewer** なら ViewerPlugin |
| チェックボックス | プラグインを使うかどうか |
| **Open** | そのプラグインのパネルを表示する。もう一度クリックすると閉じる。チェックを付けたばかりのときは、**Save** をクリックして Wafer を再起動すると、クリックできるようになる |
| **Requires: 〇〇 (△△)** | 〇〇 は、そのプラグインが使う情報を集める [CollectorPlugin](kind-collector.md)。△△ は、使う情報の名前 |

※ インストールが必要な拡張機能では、プラグインの行は、インストールすると表示されます。

※ グラフィックボードに大きな負荷がかかる拡張機能では、**Install** をクリックすると **Install HEAVY Extension** の画面が表示されます。**OK** をクリックすると、次に Wafer を起動するときにインストールします。

カードの右上には、インストールの状態が表示されます。

| 表示 | 状態 |
|---|---|
| **Install** | インストールしていないか、もう一度インストールが必要。クリックすると、次に Wafer を起動するときにインストールする |
| **Setup** | 拡張機能が更新され、追加の準備が必要。終わるまで、その拡張機能は使えない。クリックすると、次に Wafer を起動するときに準備する |
| **Restart Required** | インストールを待っている。Wafer を再起動すると始まる |
| **Installed** | インストールが終わっている |
| **No Dependencies** | インストールしなくても使える |
| **Retry** | インストールに失敗した。カーソルを合わせると理由が表示される。クリックすると、次に Wafer を起動するときにもう一度インストールする |

## 収集に使うプラグインを変更する {#collectors data-alias="Collectors Default for New Databases Per-Database Assignment データベースごと 収集 名前 まとめて HEAVY Enable Required Collector"}

**Collectors** Tab では、情報を集めるプラグインを、データベースごとに選択します。手順について、くわしくは「[収集に使うプラグインを選ぶ](metadata.md#collectors)」をご覧ください。

| 欄 | 変わるもの |
|---|---|
| **Default for New Databases** | これから追加するデータベースで使うプラグイン |
| **Per-Database Assignment** | 今あるデータベースで使うプラグイン。行がプラグイン、列がデータベース |

どちらの欄でも、**Collectors** はファイルから情報を集める [CollectorPlugin](kind-collector.md)、**Parsers** は集めた情報から別の情報を作る [ParserPlugin](kind-parser.md) です。拡張機能のカードでチェックが付いているプラグインだけが並びます。

※ **Per-Database Assignment** でプラグインの名前をクリックすると、そのプラグインのチェックを、すべてのデータベースでまとめて付けられます。すべてに付いているときは、まとめて外れます。

※ ParserPlugin には、決まった CollectorPlugin の情報を使うものがあります。その ParserPlugin を使うデータベースでは、その CollectorPlugin にもチェックを付けてください。どの CollectorPlugin かは、カードの **Requires** で確かめられます。

※ **Per-Database Assignment** で ParserPlugin にチェックを付けたときに **Enable Required Collector?** の画面が表示されたら、**Yes** をクリックします。必要な CollectorPlugin にもチェックが付きます。

※ **Required Collector Unavailable** と表示されたら、拡張機能のカードで、その CollectorPlugin にチェックを付けてから、データベースの列にもチェックを付けてください。カードにプラグインの行が無いときは、先にその[拡張機能をインストール](extensions.md#install)します。

![Collectors Tab の Per-Database Assignment の、Collectors の枠](kind_collector_databases)

## プラグインの順番を変更する {#order data-alias="Order Priority 優先 順番 並び ドラッグ High Low Grid Overlay Viewer Filter Sort Layout Command"}

1. **Order** Tab をクリックする
2. 順番を変える欄（下の表）で、プラグインの行を上下にドラッグする
3. **Save** をクリックする
4. **Restart Required** の画面の **Restart** をクリックする

Wafer が再起動し、新しい順番になります。

| 欄 | 順番で変わるもの |
|---|---|
| **Grid Priority** | [GridViewer Panel](panel-grid.md) のセル（ファイル 1 つ分の枠）の中身を、どのプラグインが表示するか。上にあるものほど優先 |
| **Overlay Priority** | GridViewer Panel のセルに重ねる表示の順番。重なるものは、この欄で下の行にあるものほど手前に表示される。並べて表示するものは、上の行にあるものから順に並ぶ |
| **Viewer Priority** | [FileViewer Panel](panel-content-viewer.md) で、どのプラグインがファイルを表示するか。上にあるものほど優先 |
| **Filter Order** | [Search Panel](panel-search.md) で追加できる条件の並び |
| **Sort Order** | ファイルを[ソートする](search.md#sort)項目の並び |
| **Layout Order** | GridViewer Panel で選択できるレイアウトの並び |
| **Rename Order** | [Batch Renamer Panel](panel-batch-renamer.md) の ＋ のメニューの並び |
| **Command Order** | メニューでの、拡張機能のコマンドのまとまりの並び |

※ 並ぶのは、拡張機能のプラグインのうち、チェックが付いているものだけです。Wafer に最初から入っていて、カードに無い、組み込みのプラグインは並びません。並べるプラグインが無い欄は表示されません。

![Order Tab の Viewer Priority。上にあるプラグインほど優先される](kind_viewer_priority)

## 変更を反映する {#restart data-alias="Restart Save Revert Not Now 再起動 反映 Viewer Restart Required Background Both 保存 取り消し"}

プラグインのオン・オフと順番、収集に使うプラグインは、**Save** をクリックし、Wafer を再起動すると反映されます。**Save** をクリックすると、**Restart Required** の画面が表示されます。

- **Restart**：すぐに再起動します。
- **Not Now**：今の状態のまま使い続けます。あとで Plugin Manager Panel の **Restart** をクリックすると反映されます。

※ データベースで使うプラグインのチェックを外したときは、先に **Confirm Disable** の画面が表示されます。くわしくは「[収集に使うプラグインを選ぶ](metadata.md#collectors)」をご覧ください。

※ **Save** や **Install** をクリックしたあと、再起動するまで、Plugin Manager Panel のいちばん下に、**Viewer Restart Required** など、**Restart Required** の付いた文字が表示されます。

※ **Save** の前に **Revert** をクリックすると、チェックと順番の変更が取り消されます。
