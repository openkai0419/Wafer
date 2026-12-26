title: DataPlugin
lead: MetaViewer Panel の情報を、専用の見た目で表示するプラグインです。
alias: データ メタデータ 情報 表示 プラグイン

## 役割 {#role data-alias="役割 グループ MetaViewer 専用 見た目 まとまり"}

DataPlugin は、「Viewer の特定のパネルに機能を足すもの」のグループに入る種類で、[MetaViewer Panel](panel-meta-viewer.md) に表示する情報のうち、1 つのまとまりの見た目を受け持ちます。そのまとまりは、項目と値の一覧に限らず、色の見本やボタンなどを使って表示されます。

※ 表示する情報を集めるのは [CollectorPlugin](kind-collector.md)・[ParserPlugin](kind-parser.md) です。ほかの種類とグループについて、くわしくは「[種類の一覧](kinds.md)」をご覧ください。

## 使われる場所 {#where data-alias="MetaViewer まとまり 色 カード 一覧 検索"}

[GridViewer Panel](panel-grid.md) でファイルをダブルクリックすると、MetaViewer Panel に、そのファイルの情報がまとまりごとに表示されます。DataPlugin があるまとまりは、専用の見た目になります。MetaViewer Panel の画像では、color のまとまり（1）に、色の見本が並んでいます。

DataPlugin が無いまとまりは、exiftool のまとまり（2）のように、項目と値の一覧で表示されます。

![MetaViewer Panel。1 は color_panel Plugin が表示する color のまとまり、2 は DataPlugin が無い exiftool のまとまり](kind_data)

※ MetaViewer Panel の見かたについて、くわしくは「[収集した情報を見る](metadata.md#view)」をご覧ください。

## この種類のプラグイン {#plugins data-alias="mark_panel color_panel comfyui_panel マーク 色 ComfyUI ワークフロー"}

| 名前 | 拡張機能 | 初期設定 | 概要 |
|---|---|---|---|
| mark_panel | 組み込み | いつもオン | ファイルに付けた[マーク](commands-selection.md#mark)の表示と変更 |
| [color_panel](extension-color.md#data-color-panel) | [color](extension-color.md) | オン | ファイルの主な色の見本 |
| [comfyui_panel](extension-text_generation.md#data-comfyui-panel) | [text_generation](extension-text_generation.md) | オフ | 画像生成 AI のアプリ ComfyUI で作成したファイルの情報の表示。ComfyUI へドラッグしてワークフローを読み込める行もある |

※ mark のまとまりは、マークを付けたファイルにだけ表示されます。

※ comfyui_panel Plugin を使うには、拡張機能 [exiftool](extension-exiftool.md)（動画・音声では [ffmpeg](extension-ffmpeg.md)）をインストールし、text_generation の comfyui Plugin（ParserPlugin）もオンにします。手順について、くわしくは「[text_generation](extension-text_generation.md#plugins)」をご覧ください。
