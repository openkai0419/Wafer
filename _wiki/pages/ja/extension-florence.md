title: florence
lead: AI が画像の内容を、英語の文で説明します。ファイル名を覚えていない写真も、lighthouse や beach のような英語の言葉で探せるようになります。
alias: AI 説明文 キャプション caption Florence-2 画像の説明 写真 自動 使いどころ

## 含まれているプラグイン {#plugins data-alias="プラグイン 種類 一覧 有効 オン 使い始める"}

florence には、次の 2 つのプラグインが含まれています。

| 種類 | 名前 |
|---|---|
| [CollectorPlugin](kind-collector.md) | [florence](#collector-florence) |
| [PanelPlugin](kind-panel.md) | [Florence-2 Settings](#panel-florence-settings) |

説明文を作る florence Plugin は、初期設定ではオフです。使うときは、次のように操作します。

1. florence を[インストール](extensions.md#install)します。

    ※ **Install** をクリックすると、**Install HEAVY Extension** の画面が表示されます。**OK** をクリックします。

    ※ Wafer が再起動すると、インストールが始まります。Plugin Manager Panel の florence のカードの表示が **Installed** に変わってから、次の操作に進みます。

2. [Plugin Manager Panel](panel-plugin-manager.md) の florence のカードで、florence Plugin にチェックを付けます。

    ※ くわしくは「[プラグインを有効にする](extensions.md#manager)」をご覧ください。

3. Plugin Manager Panel の下半分の **Collectors** Tab を表示します。
4. **Per-Database Assignment** の florence の行で、使うデータベースの列にチェックを付けます。

    ※ 手順 2 のチェックを付けるだけでは、説明文は作られません。データベースごとに選択します。くわしくは「[収集に使うプラグインを選ぶ](metadata.md#collectors)」をご覧ください。

5. **Save** をクリックします。
6. **Restart Required** の画面の **Restart** をクリックします。

Wafer が再起動し、チェックを付けたデータベースのファイルの説明文を順番に作ります。

## インストールするもの {#install data-alias="torch transformers モデル Florence-2-base Hugging Face CUDA GPU"}

インストールすると、次のものが自動でダウンロードされます。

| 名前 | 種類 | 取得元 | 使いみち |
|---|---|---|---|
| [Florence-2-base](https://huggingface.co/microsoft/Florence-2-base) | AI モデル | Hugging Face | 画像の説明文を作る AI の本体（約 450 MB） |
| torch・torchvision | Python パッケージ | PyTorch・PyPI | モデルを動かす |
| transformers・timm・einops・safetensors | Python パッケージ | PyPI | モデルを読み込む |
| pillow | Python パッケージ | PyPI | 画像をモデルに渡せる形にする |
| huggingface_hub | Python パッケージ | PyPI | モデルをダウンロードする |

※ インストールの方法は「[拡張機能のインストール](extensions.md#install)」をご覧ください。

## CollectorPlugin {#collector data-alias="収集 記録 説明文"}

### florence {#collector-florence data-default="オフ" data-alias="caption detailed more_detailed 英語 GPU CPU"}

#### 概要 {#collector-florence-summary}

画像の内容を説明する英語の文を、[バックグラウンドの収集](metadata.md)で記録できるようにします。

![FileViewer Panel の写真と、MetaViewer Panel の florence に並んだ、短い説明文の caption と、くわしい説明文の detailed・more_detailed](ext_florence_collector)

#### できること {#collector-florence-actions}

- 1 つのファイルにつき、短い順に **caption**・**detailed**・**more_detailed** の 3 つの説明文を記録します。[MetaViewer Panel](panel-meta-viewer.md) の **florence** のまとまりに表示されます。
- 記録した説明文は、[Search Panel](panel-search.md) の **Filter** で **florence.caption** などの項目を選択し、英語で入力して検索できます。くわしくは「[項目を選択して文字で検索する](search.md#text)」をご覧ください。
- 動画は Windows のサムネイル、アニメーション画像は最初のコマから、説明文を作ります。
- グラフィックボードが無くても使えます。NVIDIA のグラフィックボードがあると、説明文を速く作れます。
- [mapping](extension-mapping.md) もインストールすると、説明文を使って、[Mapping Panel](panel-mapping.md) で内容の近いファイルを近くに並べられます。

※ ZIP ファイルの中の画像の説明文は、1 枚ずつは作られません。ZIP ファイルのサムネイルから作った説明文が、中のすべての画像に表示されます。

## PanelPlugin {#panel data-alias="画面 設定"}

### Florence-2 Settings {#panel-florence-settings data-default="オン" data-alias="設定 モデル Tasks Max Tokens Num Beams プレビュー"}

#### 概要 {#panel-florence-settings-summary}

使うモデルや、作る説明文の種類を変更する [Florence-2 Settings Panel](panel-florence-2-settings.md) を加えます。ファイル 1 つで説明文を試してから、設定を保存できます。

![Florence-2 Settings Panel。ドロップした写真の下に 3 つの説明文が並び、その下に Settings がある](florence_screen)

#### できること {#panel-florence-settings-actions}

- 3 つの説明文のうち、使わないものを作らないようにして、収集にかかる時間を短くできます。
- 使うモデルを、速く作る **base**（Florence-2-base）と、より正確な **large** から選択できます。**large** は、初めて使うときに自動でダウンロードされます。
