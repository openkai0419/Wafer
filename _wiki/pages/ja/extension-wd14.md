title: wd14
lead: AI がイラストに描かれているものを見分けて、1girl や smile のような英語のタグを自動で付けます。自分でタグを付けていない画像も、long_hair や school_uniform のような英語の言葉で探せるようになります。
alias: AI タグ付け 自動タグ タガー tagger danbooru WD14 イラスト キャラクター レーティング 使いどころ

## 含まれているプラグイン {#plugins data-alias="プラグイン 種類 一覧 有効 オン 使い始める"}

wd14 には、次の 2 つのプラグインが含まれています。

| 種類 | 名前 |
|---|---|
| [CollectorPlugin](kind-collector.md) | [wd14](#collector-wd14) |
| [PanelPlugin](kind-panel.md) | [AI Tagger Settings](#panel-wd14-settings) |

タグを付ける wd14 Plugin は、初期設定ではオフです。使うときは、次のように操作します。

1. wd14 を[インストール](extensions.md#install)します。

    ※ **Install** をクリックすると、**Install HEAVY Extension** の画面が表示されます。**OK** をクリックします。

    ※ Wafer が再起動すると、インストールが始まります。Plugin Manager Panel の wd14 のカードの表示が **Installed** に変わってから、次の操作に進みます。

2. [Plugin Manager Panel](panel-plugin-manager.md) の wd14 のカードで、wd14 Plugin にチェックを付けます。

    ※ くわしくは「[プラグインを有効にする](extensions.md#manager)」をご覧ください。

3. Plugin Manager Panel の下半分の **Collectors** Tab を表示します。
4. **Per-Database Assignment** の wd14 の行で、使うデータベースの列にチェックを付けます。

    ※ 手順 2 のチェックを付けるだけでは、タグは付きません。データベースごとに選択します。くわしくは「[収集に使うプラグインを選ぶ](metadata.md#collectors)」をご覧ください。

5. **Save** をクリックします。
6. **Restart Required** の画面の **Restart** をクリックします。

Wafer が再起動し、チェックを付けたデータベースのファイルに順番にタグを付けます。

## インストールするもの {#install data-alias="onnxruntime モデル wd-swinv2-tagger-v3 Hugging Face CUDA GPU"}

インストールすると、次のものが自動でダウンロードされます。

| 名前 | 種類 | 取得元 | 使いみち |
|---|---|---|---|
| [wd-swinv2-tagger-v3](https://huggingface.co/SmilingWolf/wd-swinv2-tagger-v3) | AI モデル | Hugging Face | 画像のタグを見分ける AI の本体（約 450 MB） |
| onnxruntime-gpu | Python パッケージ | PyPI | モデルを動かす |
| nvidia-cudnn-cu12 | Python パッケージ | PyPI | NVIDIA のグラフィックボードで速く動かす（CUDA 12 も必要） |
| numpy・pillow | Python パッケージ | PyPI | 画像をモデルに渡せる形にする |
| huggingface_hub | Python パッケージ | PyPI | モデルをダウンロードする |

※ インストールの方法は「[拡張機能のインストール](extensions.md#install)」をご覧ください。

## CollectorPlugin {#collector data-alias="収集 記録 タグ"}

### wd14 {#collector-wd14 data-default="オフ" data-alias="タグ付け rating character tags GPU CPU スコア"}

#### 概要 {#collector-wd14-summary}

画像に描かれているものを AI が見分けて、英語のタグを[バックグラウンドの収集](metadata.md)で記録できるようにします。イラスト向けのモデルなので、写真ではタグが合わないことがあります。

![FileViewer Panel の子猫の写真と、MetaViewer Panel の wd14 に並んだ、その写真の rating と tags](ext_wd14_collector)

#### 追加されるもの {#collector-wd14-adds}

付けたタグが、[MetaViewer Panel](panel-meta-viewer.md) の **wd14** のまとまりに、次の項目に分かれて表示されます。見つからなかった種類の項目は並びません。

| 項目 | 中身 |
|---|---|
| **tags** | 髪型・服装・表情・背景など、描かれているもの |
| **character** | キャラクターの名前 |
| **copyright**・**artist** | 作品の名前と、作者の名前。これらを見分けられるモデルを[追加](panel-ai-tagger-settings.md#models)して使うと記録する |
| **meta** | 画像の種類や状態。**copyright**・**artist** と同じく、見分けられるモデルを追加して使うと記録する |
| **rating**・**rating_score** | 年齢制限の区分と、その確かさ（0〜1）。区分は、制限の弱い順に **general**・**sensitive**・**questionable**・**explicit** の 4 つ |
| **model** | タグ付けに使ったモデル |

※ MetaViewer Panel の右上の ＋ で自分で追加したタグやメタデータは、別のまとまりの **tag**・**meta** に表示されます。

#### できること {#collector-wd14-actions}

- 記録したタグは、[Search Panel](panel-search.md) の **Filter** で **wd14.tags** などの項目を選択し、英語で入力して検索できます。くわしくは「[項目を選択して文字で検索する](search.md#text)」をご覧ください。
- 動画は Windows のサムネイル、アニメーション画像は最初のコマから、タグを付けます。
- グラフィックボードが無くても使えます。NVIDIA のグラフィックボードがあるときは、CUDA 12 もインストールすると、タグを速く付けられます。CUDA 12 は、NVIDIA の [CUDA Toolkit](https://developer.nvidia.com/cuda-toolkit-archive) か、拡張機能 [florence](extension-florence.md) をインストールすると使えます。

※ ZIP ファイルの中の画像には、1 枚ずつのタグは付きません。ZIP ファイルのサムネイルから付けたタグが、中のすべての画像に表示されます。

## PanelPlugin {#panel data-alias="画面 設定 しきい値"}

### AI Tagger Settings {#panel-wd14-settings data-default="オン" data-alias="設定 モデル しきい値 Threshold Blacklist プレビュー"}

#### 概要 {#panel-wd14-settings-summary}

使うモデルや、記録するタグを変更する [AI Tagger Settings Panel](panel-ai-tagger-settings.md) を加えます。ファイル 1 つでタグの付き方を試してから、設定を保存できます。

![AI Tagger Settings Panel。ドロップした写真の右に、記録されるタグの Output と、スコアの付いた Raw が並び、下に Settings がある](ai_tagger_screen)

#### できること {#panel-wd14-settings-actions}

- **Threshold**（どれくらい確かなタグまで記録するか）を変えると、記録されるタグがどう変わるかを、その場で確かめられます。
- 使うモデルを選択できます。
- 記録したくないタグを、クリックで除外できます。
