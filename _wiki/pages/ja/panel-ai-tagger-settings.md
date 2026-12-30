title: AI Tagger Settings Panel
lead: AI が付けるタグの数や種類を変更します。ファイル 1 つで付き方を試してから、設定を保存できます。

## AI Tagger Settings Panel の画面 {#screen data-alias="画面 見かた Output Raw Settings Re Preview Search tags Hits プレビュー"}

拡張機能 [wd14](extension-wd14.md) の画面です。[メニュー](menu.md)の [**Panel › AI Tagger Settings**](commands-panel.md#panel.toggle_ai_tagger_settings) を選択すると表示されます。

- プレビュー（1）：AI Tagger Settings Panel にドロップしたファイルです。
- **Output**（2）：今の設定で記録されるタグです。
- **Raw**（3）：ファイルを調べて見つかったタグと、確かさを表すスコアです。1 に近いほど確かです。
- **Settings**（4）：モデルや、記録するタグの設定です。

![AI Tagger Settings Panel。プレビュー（1）、Output（2）、Raw（3）、Settings（4）](ai_tagger_screen)

## タグの付き方を試す {#try data-alias="試す しきい値 Threshold 増やす 減らす 多い 少ない ドロップ Character General Rating"}

先に、wd14 Plugin をオンにして、タグを付けるデータベースを選択します。手順は「[含まれているプラグイン](extension-wd14.md#plugins)」をご覧ください。

1. AI Tagger Settings Panel に、[GridViewer Panel](panel-grid.md) のファイルをドロップする

    ※ 初めてのときや、しばらく使わなかったあとは、モデルの準備に時間がかかります。

2. **Settings** の **General** の **Threshold** を変更する

    ※ **Threshold** は、記録するスコアの下限です。大きくすると、確かなタグだけが残ります。小さくすると、確かさの低いタグも残ります。

    ※ ドロップしたときより小さくしたときは、プレビューの下の **Re Preview** をクリックします。ファイルをもう一度調べて、増えたタグを表示します。

3. **Output** で、記録されるタグを確かめる

変更した設定を使うには、**Save** をクリックして保存します。すでに記録したタグをどうするかは、そのときに選択します。くわしくは、下の「設定を保存する」をご覧ください。

※ キャラクター・作品・作者のタグは、**Character** の **Threshold** で変更します。

※ タグが多いときは、**Search tags** で探せます。入力した文字と同じ部分に色が付きます。`,` で区切ると、いくつもの言葉をまとめて探せます。

![ファイルをドロップするとタグが表示され、General の Threshold を大きくすると、Output のタグが減るところ](ai_tagger_try)

## 記録しないタグを選ぶ {#blacklist data-alias="除外 ブラックリスト Tag Blacklist 要らない 不要 消す Clear All"}

1. ファイルをドロップして、タグを表示する
2. **Raw** で、記録したくないタグをクリックする

クリックしたタグは、取り消し線が付いて **Tag Blacklist** に加わり、**Output** から消えます。もう一度クリックすると、元に戻ります。この設定を使うには、**Save** をクリックして保存します。

! 保存するときの確認の画面では、**Delete existing WD14 data** に初めからチェックが付いています。そのまま保存すると、除外したタグだけでなく、AI が付けたタグをすべて消して、付け直します。くわしくは、下の「設定を保存する」をご覧ください。

※ 除外できるのは、**Raw** の **Tags** のタグと、**Meta** のタグです。**Meta** は画像の種類や状態を表すタグで、見分けられるモデルを使ったときに表示されます。

※ **Tag Blacklist** の **Clear All** をクリックすると、すべて元に戻ります。

![Raw のタグをクリックすると、取り消し線が付いて Tag Blacklist に加わり、Output から消えるところ](ai_tagger_blacklist)

## 設定を保存する {#save data-alias="保存 反映 付け直す 集め直す Save Revert Reset Defaults Delete existing WD14 data Re-collect すべてのデータベース"}

1. **Settings** の右の **Save** をクリックする
2. 確認の画面で、すでに記録したタグをどうするかを選択する

    ※ **Delete existing WD14 data** は、AI が付けたタグを、すべてのデータベースからすべて消します。wd14 Plugin を使うデータベースでは、**Re-collect** にチェックが無くても、そのあと新しい設定でタグを付け直します。

    ※ **Re-collect** だけにチェックを付けると、消さずに、新しい設定でタグを付け直します。前のタグのうち、記録しないように変更した種類と、新しい設定で 1 つも見つからなかった種類（**character** など）は、そのまま残ります。

    ※ 前のタグをそのまま残すときは、両方のチェックを外します。新しい設定は、これから付けるタグに使われます。

    ※ 初めは、**Tag Blacklist** にタグを足しただけのときは **Delete existing WD14 data** に、タグを外しただけのときは **Re-collect** に、ほかの設定を変更したときは両方に、チェックが付いています。

3. 確認の画面の **Save** をクリックする

設定は、すべてのデータベースに反映されます。

! 消したタグは、元に戻せません。wd14 Plugin がオフのときや、wd14 Plugin を使わないデータベースでは、付け直されず、消えたままになります。つながっていない外付けドライブなどのファイルのタグも消え、つなぎ直しても自動では付け直されないので、先にドライブをつないでください。AI が付けたタグの値を自分で変更していたときは、その値も **Delete existing WD14 data** で消え、**Re-collect** で上書きされます。残したい値は、先に [MetaViewer Panel](panel-meta-viewer.md) で **Lock** します。くわしくは「[値を変更する・上書きされないようにする](metadata.md#edit)」をご覧ください。

※ MetaViewer Panel の **tag**・**meta** のまとまりに自分で追加したタグ・メタデータと、マークは消えません。**wd14** のまとまりの ＋ で自分で追加した項目は、AI が付けたタグといっしょに消えます。

※ ファイルが多いと、付け直しに時間がかかります。

※ **Revert** をクリックすると、最後に保存した設定に戻ります。**Reset Defaults** をクリックすると、初期設定になります。初期設定を使うときは、続けて **Save** をクリックします。

## 設定の項目 {#settings data-alias="項目 一覧 Model Rating Character General Tag Blacklist Device Info Top name only Top + score All individual"}

**Rating**・**Character**・**General** は、名前の左のチェックを外すと、その種類のタグを記録しません。**Tag Blacklist** のチェックを外すと、並んでいるタグも記録します。初めは、すべてにチェックが付いています。

| 項目 | 設定すること | 初期設定 |
|---|---|---|
| **Model** | タグを見分けるモデル。変更すると、ドロップしたファイルをすぐに調べ直す | wd-swinv2-tagger-v3 |
| **Rating** | 年齢制限の区分の記録のしかた。**Top name only**：いちばん合う区分だけ。**Top + score**：その区分とスコア。**All individual**：すべての区分のスコア | **Top + score** |
| **Character** | キャラクター・作品・作者のタグの **Threshold**（記録するスコアの下限）。0.001〜1 | 0.8 |
| **General** | 服装や背景など、そのほかのタグ（**Raw** の **Tags** と **Meta**）の **Threshold**。0.001〜1 | 0.057 |
| **Tag Blacklist** | 記録しないタグ | なし |

※ いちばん下の **Device Info** には、モデルを動かせる装置が表示されます。NVIDIA のグラフィックボードは **CUDA** と表示されます。使うには、CUDA 12 のインストールも要ります。くわしくは「[wd14](extension-wd14.md#collector-wd14)」をご覧ください。

## ほかのモデルを追加する {#models data-alias="モデル 追加 変更 入れ替え onnx selected_tags.csv tagger.json eva02 pixai Hugging Face Reload models folder"}

モデルを替えると、見分けられるタグや、確かさが変わります。wd-eva02-large-tagger-v3 を追加する例です。

1. [配布ページ](https://huggingface.co/SmilingWolf/wd-eva02-large-tagger-v3/tree/main)で、`model.onnx` と `selected_tags.csv` をダウンロードする
2. Wafer.exe があるフォルダの `extensions/wd14/lib/models` に、`wd-eva02-large-tagger-v3` という名前のフォルダを作る

    ※ フォルダの名前が、**Model** のプルダウンに表示されます。

3. 作ったフォルダに、ダウンロードした 2 つのファイルを置く
4. AI Tagger Settings Panel の **Model** の右の回転矢印のアイコンをクリックする
5. **Model** のプルダウンで、追加したモデルを選択する
6. **Save** をクリックする
7. 確認の画面の **Save** をクリックする

    ※ 初めは、AI が付けたタグをすべて消して付け直すように、両方のチェックが付いています。前のタグを残すときは、両方のチェックを外します。くわしくは、上の「設定を保存する」をご覧ください。

追加したモデルで、タグが付けられます。

※ 保存する前に、ファイルをドロップして、追加したモデルでのタグの付き方を試せます。

※ ほかのモデルに要るファイルと設定は、同じ `extensions/wd14` フォルダの `README.md`（英語）にあります。

※ ちょうどよい **Threshold** は、モデルによって変わります。

## タグが表示されないとき {#trouble data-alias="エラー 表示されない Error Collector not running or timed out unknown"}

**Error: Collector not running or timed out** と表示されるときは、次のどちらかです。

- wd14 Plugin がオフか、使うデータベースを選択していない：「[含まれているプラグイン](extension-wd14.md#plugins)」の手順で、両方にチェックを付けます。
- モデルを準備している：少し待ってから **Re Preview** をクリックします。
