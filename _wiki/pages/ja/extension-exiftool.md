title: exiftool
lead: 画像ファイルに書き込まれた撮影日時・カメラ・レンズなどの情報を記録できます。ファイル名を覚えていなくても、撮影したときの設定やカメラを手がかりに探せます。
alias: ExifTool Exif EXIF IPTC XMP 撮影日時 カメラ レンズ 絞り ISO 位置情報 GPS 写真の情報 メタデータ 使いどころ

## 含まれているプラグイン {#plugins data-alias="プラグイン 種類 一覧"}

exiftool をインストールすると、次の 2 つのプラグインが加わります。

※ それぞれのオンとオフは、[Plugin Manager Panel](panel-plugin-manager.md) で切り替えられます。くわしくは「[プラグインを有効にする](extensions.md#manager)」をご覧ください。

| 種類 | 名前 |
|---|---|
| [CollectorPlugin](kind-collector.md) | [exiftool](#collector-exiftool) |
| [PanelPlugin](kind-panel.md) | [ExifTool Preview](#panel-exiftool-settings) |

## インストールするもの {#install data-alias="ExifTool exiftool.org ダウンロード ライセンス"}

インストールすると、次のプログラムの最新版を取得します。

| 名前 | 種類 | 取得元 | 使いみち |
|---|---|---|---|
| ExifTool | プログラム | [exiftool.org](https://exiftool.org/)・SourceForge | 画像ファイルの情報の読み取り |

※ くわしくは「[拡張機能のインストール](extensions.md#install)」をご覧ください。

## CollectorPlugin {#collector data-alias="収集 記録"}

### exiftool {#collector-exiftool data-default="オン" data-alias="Model DateTimeOriginal FNumber ISO キー RAW"}

#### 概要 {#collector-exiftool-summary}

画像ファイルに書き込まれた情報を、[バックグラウンドの収集](metadata.md)で記録できるようにします。記録した情報は、[MetaViewer Panel](panel-meta-viewer.md) の **exiftool** に表示されます。画像ファイルは読み取るだけで、書き換えません。

![MetaViewer Panel の exiftool に、レンズ・撮影日時・シャッター速度・絞りなどが並んでいるところ](ext_exiftool)

#### 対応拡張子 {#collector-exiftool-files}

.jpg .jpeg .png .bmp .gif .webp .tiff .tif .heic .heif .avif .jxl .cr2 .cr3 .nef .arw .orf .rw2 .dng .raf .pef .srw .psd .ico .apng

※ ZIP ファイルの中の画像の情報は、記録されません。

#### 追加されるもの {#collector-exiftool-adds}

ExifTool が読み取った情報が、項目として記録されます。項目の名前は、「ExifIFD:ISO」のように、情報の分類（ExifIFD）と情報の名前（ISO）をつないだものです。撮影した写真には、次のような項目があります。

| 項目 | 内容 |
|---|---|
| IFD0:Make・IFD0:Model | カメラのメーカー・機種 |
| ExifIFD:LensModel | レンズ |
| ExifIFD:DateTimeOriginal | 撮影日時（例：2025:05:18 09:42:10） |
| ExifIFD:FNumber | 絞り（例：5.6） |
| ExifIFD:ExposureTime | シャッター速度（例：1/500） |
| ExifIFD:ISO | ISO 感度（例：400） |
| ExifIFD:FocalLength | 焦点距離（例：200.0 mm） |

※ 画像のサイズなど、ExifTool が調べたり計算したりした情報も、**File:〜** や **Composite:〜** の項目として記録されます。

※ 書き込まれている情報は、カメラやアプリによって違います。実際のファイルの項目は、[ExifTool Preview Panel](panel-exiftool-preview.md) で確かめられます。

#### できること {#collector-exiftool-actions}

- [Search Panel](panel-search.md) で項目を選択して検索できます。たとえば **exiftool** の **IFD0:Model** を選択してカメラの機種を入力すると、そのカメラで撮影した写真に絞り込めます。くわしくは「[項目を選択して文字で検索する](search.md#text)」をご覧ください。
- [Batch Renamer Panel](panel-batch-renamer.md) で **Meta (Raw)** の列を加え、**Key** で項目を選択すると、撮影日時などをファイル名に使えます。「:」や「/」はファイル名に使えないので、列の **Replace** でほかの文字に置き換えます。くわしくは「[列の文字を加工する](panel-batch-renamer.md#post)」をご覧ください。
- [text_generation](extension-text_generation.md) のプラグインもオンにすると、画像に書き込まれた生成 AI のプロンプトなどが、項目ごとに分かれて [MetaViewer Panel](panel-meta-viewer.md) に表示されます。オンにする手順について、くわしくは「[text_generation](extension-text_generation.md#plugins)」をご覧ください。

※ 記録する項目は選択できます。くわしくは「[記録する項目を選ぶ](metadata.md#filter)」をご覧ください。

※ データベースごとに、収集に使うかを切り替えられます。情報が集まらないときは、[Plugin Manager Panel](panel-plugin-manager.md) の **Collectors** Tab で、使うデータベースの列にチェックが付いているかを確かめてください。くわしくは「[収集に使うプラグインを選ぶ](metadata.md#collectors)」をご覧ください。

## PanelPlugin {#panel data-alias="パネル"}

### ExifTool Preview {#panel-exiftool-settings data-default="オン" data-alias="プレビュー ドロップ 項目 確認"}

#### 概要 {#panel-exiftool-settings-summary}

[ExifTool Preview Panel](panel-exiftool-preview.md) を使えるようにします。ファイルをドロップすると、書き込まれている情報をその場で確かめ、記録する項目を選択できます。

![ExifTool Preview Panel に写真をドロップしたところ](exiftool_preview)

#### 追加されるもの {#panel-exiftool-settings-adds}

[メニュー](menu.md)の **Panel** に、[**ExifTool Preview**](commands-panel.md#panel.toggle_exiftool_preview) が加わります。

#### できること {#panel-exiftool-settings-actions}

- Wafer に追加していないファイルの情報も、ドロップするだけで見られます。
- 実際の値を見ながら、要らない項目を記録から外せます。外した項目は、どのファイルからも記録されなくなります。くわしくは「[記録する項目を選択する](panel-exiftool-preview.md#keys)」をご覧ください。
