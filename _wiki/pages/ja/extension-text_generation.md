title: text_generation
lead: AI で生成した画像などのファイルに埋め込まれたプロンプトや設定を、項目に分けて記録します。プロンプトの言葉でファイルを探したり、気に入った画像の設定を確かめたりするときに役立ちます。
alias: 生成AI AI画像 プロンプト prompt NovelAI Stable Diffusion WebUI Forge ComfyUI ワークフロー seed 使いどころ

## 含まれているプラグイン {#plugins data-alias="プラグイン 種類 一覧 有効 オン 使い始める"}

text_generation には、次の 4 つのプラグインが含まれています。

| 種類 | 名前 |
|---|---|
| [ParserPlugin](kind-parser.md) | [comfyui](#parser-comfyui)<br>[novelai](#parser-novelai)<br>[webui](#parser-webui) |
| [DataPlugin](kind-key_value_panel.md) | [comfyui_panel](#data-comfyui-panel) |

text_generation は、インストールしなくても使えます。どのプラグインも、[exiftool](extension-exiftool.md) などがファイルから集めた情報を項目に分けるので、exiftool のインストールが必要です。

初期設定ではどれもオフです。使うときは、次のように操作します。

1. exiftool を[インストール](extensions.md#install)します。

    ※ ComfyUI で生成した動画・音声には、[ffmpeg](extension-ffmpeg.md) もインストールします。

2. [Plugin Manager Panel](panel-plugin-manager.md) の text_generation のカードで、使うプラグインにチェックを付けます。

    ※ 生成したソフトに合わせて選択します。NovelAI は novelai、Stable Diffusion WebUI・Forge は webui、ComfyUI は comfyui です。comfyui_panel は、comfyui と一緒に使います。

    ※ くわしくは「[プラグインを有効にする](extensions.md#manager)」をご覧ください。

3. 下半分の **Collectors** Tab の **Per-Database Assignment** で、同じプラグインの行の、使うデータベースの列にチェックを付けます。

    ※ exiftool Plugin の行にも、チェックが必要です。**Enable Required Collector?** の画面が表示されたら、**Yes** をクリックすると、チェックが付きます。ffmpeg をインストールしたときは、ffmpeg Plugin の行にも付けます。

    ※ comfyui_panel Plugin は情報を集めないので、行はありません。手順 2 のチェックだけで使えます。

    ※ くわしくは「[収集に使うプラグインを選ぶ](metadata.md#collectors)」をご覧ください。

4. **Save** をクリックします。
5. **Restart Required** の画面の **Restart** をクリックします。

Wafer が再起動し、プロンプトや設定が項目に分けて記録されます。前に収集したファイルも項目に分けます。記録した項目は、[MetaViewer Panel](panel-meta-viewer.md) の、プラグインの名前のまとまりに表示されます。

## ParserPlugin {#parser data-alias="収集 記録 プロンプト 生成情報"}

### comfyui {#parser-comfyui data-default="オフ" data-alias="ComfyUI ノード ワークフロー workflow KSampler 動画 音声"}

#### 概要 {#parser-comfyui-summary}

[ComfyUI](https://www.comfy.org/) でファイルを生成したときの設定を、ノードごとの項目に分けて記録できるようにします。

#### 対応拡張子 {#parser-comfyui-files}

.png .webp .flac .mp3 .mp4 .mov

#### できること {#parser-comfyui-actions}

- 項目の名前は、`KSampler#0/seed` のように「ノードの種類#番号/設定」の形です。同じ種類のノードが複数あるときは、番号で見分けられます。
- プロンプトは、文字を入力したノードの項目に記録されます。たとえば、ComfyUI の標準のワークフローでは `CLIPTextEncode#0/text` です。
- 記録した項目は、[Search Panel](panel-search.md) の **Filter** で選択して検索できます。くわしくは「[項目を選択して文字で検索する](search.md#text)」をご覧ください。
- ワークフロー（ノードのつながり）も記録します。[comfyui_panel Plugin](#data-comfyui-panel) を使うと、ComfyUI で開き直せます。

### novelai {#parser-novelai data-default="オフ" data-alias="NovelAI NAI キャラクター v4 prompt uc"}

#### 概要 {#parser-novelai-summary}

[NovelAI](https://novelai.net/) で生成した画像のプロンプトと設定を、項目に分けて記録できるようにします。

![MetaViewer Panel の novelai のまとまり。prompt・seed・steps・sampler などの項目に分かれている](ext_text_novelai)

#### できること {#parser-novelai-actions}

- プロンプト（**prompt**）・シード（**seed**）・ステップ数（**steps**）・サンプラー（**sampler**）などが、それぞれ 1 つの項目になります。
- V4 以降のモデルのキャラクターごとのプロンプトは、**prompt** とは別に、**v4_prompt/caption/char_captions** という 1 つの項目にまとめて記録します。
- 記録した項目は、[Search Panel](panel-search.md) の **Filter** で選択して検索できます。くわしくは「[項目を選択して文字で検索する](search.md#text)」をご覧ください。

### webui {#parser-webui data-default="オフ" data-alias="Stable Diffusion WebUI AUTOMATIC1111 Forge infotext parameters negative_prompt"}

#### 概要 {#parser-webui-summary}

Stable Diffusion WebUI や Forge で生成した画像のプロンプトと設定を、項目に分けて記録できるようにします。

![MetaViewer Panel の webui のまとまり。prompt・negative_prompt・Steps・Seed などの項目に分かれている](ext_text_webui)

#### できること {#parser-webui-actions}

- プロンプト（**prompt**）・ネガティブプロンプト（**negative_prompt**）・ステップ数（**Steps**）・シード（**Seed**）・モデル（**Model**）などが、それぞれ 1 つの項目になります。
- 画像のサイズは、**width** と **height** に分けて記録します。
- 記録した項目は、[Search Panel](panel-search.md) の **Filter** で選択して検索できます。くわしくは「[項目を選択して文字で検索する](search.md#text)」をご覧ください。

※ この「WebUI」は画像を生成するソフトの名前で、[Wafer の WebUI](webui-start.md) とは別のものです。

## DataPlugin {#data data-alias="MetaViewer ComfyUI ドラッグ"}

### comfyui_panel {#data-comfyui-panel data-default="オフ" data-alias="ComfyUI ワークフロー workflow ドラッグ 読み込む json"}

#### 概要 {#data-comfyui-panel-summary}

[MetaViewer Panel](panel-meta-viewer.md) の **comfyui** のまとまりに、ワークフローを ComfyUI へ渡すバーを加えます。気に入った画像を生成したときのワークフローを、すぐに開き直せます。

![MetaViewer Panel の comfyui のまとまり。上に Drag here into ComfyUI to load workflow のバーがあり、下にノードごとの項目が並ぶ](ext_text_comfyui)

#### できること {#data-comfyui-panel-actions}

- バーは、[comfyui Plugin](#parser-comfyui) がワークフローを記録したファイルを表示すると出ます。comfyui Plugin もオンにしてください。
- **Drag here into ComfyUI to load workflow** のバーを、ブラウザなどで開いた ComfyUI の画面へドラッグすると、そのファイルのワークフローが開きます。
