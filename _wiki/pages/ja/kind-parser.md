title: ParserPlugin
lead: 集めた情報から、新しい情報を作って記録するプラグインです。
alias: パーサー 解析 収集 プロンプト 重複 プラグイン

## 役割 {#role data-alias="役割 グループ 収集 記録 データベース 増える 情報"}

ParserPlugin は、「バックグラウンドの収集で使われるもの」のグループに入る種類です。[CollectorPlugin](kind-collector.md) などが[データベース](folders.md#database)に記録した情報を読み取り、項目に分けたり、ファイルどうしで比べたりして、新しい情報を作って記録します。

たとえば、Stable Diffusion WebUI で生成した画像では、exiftool Plugin が集めた 1 つの長い文章から、webui Plugin がプロンプト（画像を生成するときに入力した言葉）などを取り出し、別々の項目にします。Duplicate Plugin は、ファイルどうしを比べて、中身が同じファイルを見つけます。

※ webui Plugin の「WebUI」は画像を生成するソフトの名前で、[Wafer の WebUI](webui-start.md) とは別のものです。

※ ほかの種類とグループについて、くわしくは「[種類の一覧](kinds.md)」をご覧ください。

## 使われる場所 {#where data-alias="Indexer バックグラウンド 自動 MetaViewer Search 検索 まとまり"}

[Indexer](structure.md#indexer) が、バックグラウンドで使います。ファイルが追加・変更されたり、もとになる情報が集まったりすると、自動で新しい情報を作ります。

作った情報は、[MetaViewer Panel](panel-meta-viewer.md) に、プラグインの名前のまとまりで表示されます。[Search Panel](panel-search.md) での検索にも使えます。

※ Full Hash Plugin の結果は、**source** のまとまりの **file_hash** に表示されます。

※ 情報の見かたについて、くわしくは「[収集した情報を見る](metadata.md#view)」をご覧ください。

![webui Plugin が作った、MetaViewer Panel の webui のまとまり](ext_text_webui)

## プラグインの使われ方 {#use data-alias="Collectors Per-Database Assignment データベースごと オン オフ 複数 増えない 必要 もとになる"}

同じ情報をもとにする ParserPlugin が複数あるときは、すべてが働きます。たとえば、novelai Plugin と webui Plugin の両方をオンにしておくと、どちらのソフトで生成した画像も項目に分けられます。

使うプラグインは、[Plugin Manager Panel](panel-plugin-manager.md) の **Collectors** Tab の **Per-Database Assignment** で、データベースごとに選択します。チェックを付けて **Save** をクリックし、Wafer を再起動すると、すでに収集したファイルからも新しい情報を作ります。

※ comfyui・novelai・webui は、[exiftool](extension-exiftool.md) などの CollectorPlugin が集めた情報をもとにします。その拡張機能もインストールし、同じデータベースで使うように選択します。必要なプラグインの名前は、拡張機能のカードの、それぞれの行の **Requires** に表示されます。

※ 初期設定がオフのプラグインを使うには、拡張機能のカードと、使うデータベースの列の両方にチェックが必要です。カードについて、くわしくは「[プラグインを有効にする](extensions.md#manager)」をご覧ください。

※ データベースの列にチェックを付ける手順について、くわしくは「[収集に使うプラグインを選ぶ](metadata.md#collectors)」をご覧ください。

## この種類のプラグイン {#plugins data-alias="comfyui novelai webui Duplicate Full Hash Mapping プロンプト 重複 地図 マップ"}

どのプラグインも、拡張機能に含まれています。

| 名前 | 拡張機能 | 初期設定 | 概要 |
|---|---|---|---|
| [comfyui](extension-text_generation.md#parser-comfyui) | [text_generation](extension-text_generation.md) | オフ | ComfyUI で生成したファイルのノードごとの設定とワークフロー |
| [novelai](extension-text_generation.md#parser-novelai) | [text_generation](extension-text_generation.md) | オフ | NovelAI で生成した画像のプロンプトと設定 |
| [webui](extension-text_generation.md#parser-webui) | [text_generation](extension-text_generation.md) | オフ | Stable Diffusion WebUI・Forge で生成した画像のプロンプトと設定 |
| [Duplicate](extension-duplicate.md#parser-duplicate) | [duplicate](extension-duplicate.md) | オフ | 中身が同じファイルが、ほかにもあるかどうか |
| [Full Hash](extension-duplicate.md#parser-full-hash) | [duplicate](extension-duplicate.md) | オフ | ファイル全体を読み取って計算した値（**file_hash**）。Duplicate の判定が、より正確になる |
| [Mapping](extension-mapping.md#parser-mapping) | [mapping](extension-mapping.md) | オン | [Mapping Panel](panel-mapping.md) でのファイルの位置とグループ |

※ 「初期設定」は、拡張機能のカードのチェックです。Mapping を使うには、データベースの列にもチェックを付け、Mapping Panel で比べる項目を選択します。くわしくは「[マップを使う準備をする](panel-mapping.md#setup)」をご覧ください。
