title: CollectorPlugin
lead: ファイルから情報を集めて記録するプラグインです。
alias: コレクター 収集 プラグイン

## 役割 {#role data-alias="役割 グループ 収集 記録 データベース 増える 情報"}

CollectorPlugin は、「バックグラウンドの収集で使われるもの」のグループに入る種類で、[ソースフォルダ](folders.md)のファイルを読み取り、集めた情報を[データベース](folders.md#database)に記録します。インストールすると、ファイルから集めて記録する情報が増えます。

※ 名前・サイズ・日時などの基本の情報は、CollectorPlugin が無くても記録されます。

※ 集めた情報をもとに別の情報を作るのは [ParserPlugin](kind-parser.md) です。ほかの種類とグループについて、くわしくは「[種類の一覧](kinds.md)」をご覧ください。

## 使われる場所 {#where data-alias="Indexer バックグラウンド 自動 MetaViewer Search 検索 WebUI まとまり"}

[Indexer](structure.md#indexer) が、バックグラウンドで使います。ソースフォルダのファイルを追加・変更すると、そのファイルの情報を自動で集めます。

集めた情報は、[MetaViewer Panel](panel-meta-viewer.md) に、プラグインごとのまとまりで表示されます。[Search Panel](panel-search.md) での検索にも使えます。

MetaViewer Panel の画像では、1 つの動画から、Color Plugin（1）と ffmpeg Plugin（2）がそれぞれ情報を集めています。

※ 情報の見かたについて、くわしくは「[収集した情報を見る](metadata.md#view)」をご覧ください。

※ [WebUI](webui-browse.md#info) でも、集めた情報を表示・検索できます。

![動画を表示したときの MetaViewer Panel。1 は Color Plugin、2 は ffmpeg Plugin が集めた情報](kind_collector)

## プラグインの使われ方 {#use data-alias="Collectors Per-Database Assignment データベースごと オン オフ 複数 集まらない 増えない 集め直す 収集し直す Recollect"}

1 つのファイルに対応する CollectorPlugin が複数あるときは、すべてが情報を集めます。

使うプラグインは、[Plugin Manager Panel](panel-plugin-manager.md) の **Collectors** Tab の **Per-Database Assignment** で、データベースごとに選択します。チェックを付けて **Save** をクリックし、Wafer を再起動すると、すでにあるファイルの情報も集めます。

![Plugin Manager Panel の Collectors Tab の Per-Database Assignment。プラグインごとの行と、データベースごとの列にチェックが並ぶ](kind_collector_databases)

※ データベースを追加したあとや、**Collectors** Tab の変更を **Save** で保存したあとにインストールしたプラグインには、チェックが付いていないことがあります。情報が増えないときは、使うデータベースの列を確認してください。

※ 初期設定がオフのプラグインを使うには、Plugin Manager Panel の拡張機能のカードと、使うデータベースの列の両方にチェックが必要です。カードでチェックを付けると、すぐに **Collectors** Tab に行が加わります。カードについて、くわしくは「[プラグインを有効にする](extensions.md#manager)」をご覧ください。

※ チェックを付ける手順について、くわしくは「[収集に使うプラグインを選ぶ](metadata.md#collectors)」をご覧ください。

※ [メニュー](menu.md)の [**Selection › Recollect › This Database › Specific collector**](commands-selection.md#file.recollect.db.reset_prefix) では、1 つのプラグインの情報だけを、データベースのすべてのファイルについて収集し直せます。

## この種類のプラグイン {#plugins data-alias="zip exiftool ffmpeg wd14 florence color 撮影日時 解像度 タグ 色"}

どのプラグインも、拡張機能に含まれています。

| 名前 | 拡張機能 | 初期設定 | 概要 |
|---|---|---|---|
| [zip](extension-zip.md#collector-zip) | [zip](extension-zip.md) | オン | ZIP ファイルの中のファイルの一覧。中のファイルも [GridViewer Panel](panel-grid.md) に並ぶ |
| [exiftool](extension-exiftool.md#collector-exiftool) | [exiftool](extension-exiftool.md) | オン | 画像の撮影日時・カメラ設定など、画像ファイルに書き込まれた情報 |
| [ffmpeg](extension-ffmpeg.md#collector-ffmpeg) | [ffmpeg](extension-ffmpeg.md) | オン | 動画・音声の長さ・解像度・コーデックなど |
| [wd14](extension-wd14.md#collector-wd14) | [wd14](extension-wd14.md) | オフ | AI が画像に付けるタグ |
| [florence](extension-florence.md#collector-florence) | [florence](extension-florence.md) | オフ | AI が作る画像の説明文 |
| [Color](extension-color.md#collector-color) | [color](extension-color.md) | オン | 画像・動画の主な色。色による絞り込みに使う |

※ AI 生成画像のプロンプトを集める [text_generation](extension-text_generation.md) に含まれているのは、ParserPlugin です。
