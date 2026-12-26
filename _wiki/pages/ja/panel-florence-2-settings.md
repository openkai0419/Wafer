title: Florence-2 Settings Panel
lead: AI が作る画像の説明文の種類や、使うモデルを変更します。ファイル 1 つで説明文を試してから、設定を保存できます。

## Florence-2 Settings Panel の画面 {#screen data-alias="画面 見かた Preview Settings Device Info Re Preview"}

AI が画像の説明文を作る拡張機能 [florence](extension-florence.md) の画面です。[メニュー](menu.md)の [**Panel › Florence-2 Settings**](commands-panel.md#panel.toggle_florence-2_settings) を選択すると表示されます。

- **Preview**（1）：Florence-2 Settings Panel にドロップしたファイルです。
- 説明文（2）：ドロップしたファイルの説明文です。**Settings** の設定で、どんな説明文が作られるかを試せます。
- **Settings**（3）：モデルや、作る説明文の設定です。

![Florence-2 Settings Panel。Preview（1）、説明文（2）、Settings（3）](florence_screen)

## 説明文を試す {#try data-alias="試す プレビュー ドロップ Tasks Re Preview caption detailed more_detailed"}

先に、florence Plugin をオンにして、説明文を作るデータベースを選択します。手順は「[含まれているプラグイン](extension-florence.md#plugins)」をご覧ください。

1. Florence-2 Settings Panel に、[GridViewer Panel](panel-grid.md) のファイルをドロップする

    説明文が表示されます。

    ※ 初めてのときや、しばらく使わなかったあとは、モデルの準備に時間がかかります。

2. **Settings** の設定を変更する

    ※ たとえば、**MORE_DETAILED_CAPTION** のチェックを外すと、いちばんくわしい説明文を作らなくなります。

3. **Re Preview** をクリックする

変更した設定での説明文が表示されます。この設定を収集に使うには、**Save** をクリックして保存します。

![ファイルをドロップすると説明文が表示され、MORE_DETAILED_CAPTION のチェックを外して Re Preview をクリックすると、いちばん長い説明文が無くなるところ](florence_try)

## 設定を保存する {#save data-alias="保存 反映 作り直す Save Revert Reset Defaults Delete existing Florence data Re-collect すべてのデータベース"}

1. いちばん下の **Save** をクリックする
2. 確認の画面で、すでに記録した説明文をどうするかを選択する

    ※ **Delete existing Florence data** は、すべてのデータベースから、AI が作った説明文を消します。**Re-collect** は、新しい設定で説明文を作り直します。両方にチェックを付けると、消してから作り直します。

    ※ すでに記録した説明文をそのまま残すときは、両方のチェックを外します。新しい設定は、これから作る説明文に使われます。

3. 確認の画面の **Save** をクリックする

設定は、すべてのデータベースに反映されます。

※ ファイルが多いと、作り直しに時間がかかります。

※ **Revert** をクリックすると、最後に保存した設定に戻ります。**Reset Defaults** をクリックすると、初期設定になります。初期設定を使うときは、続けて **Save** をクリックします。

## 設定の項目 {#settings data-alias="項目 一覧 Model base large Tasks CAPTION DETAILED_CAPTION MORE_DETAILED_CAPTION Max Tokens Num Beams Device Info"}

| 項目 | 設定すること | 選択できる値（初期設定） |
|---|---|---|
| **Model** | 説明文を作るモデル。**large** はより正確だが、時間とメモリが多く要る | **base**・**large**（**base**） |
| **Tasks** | 作る説明文。**CAPTION** は短い文、**DETAILED_CAPTION** はくわしい文、**MORE_DETAILED_CAPTION** はいちばんくわしい文。減らすほど速く終わる | オン・オフ（すべてオン） |
| **Max Tokens** | 1 つの説明文の長さの上限。単位は、文字ではなくトークン（単語や、その一部）。文が途中で切れるときに大きくする | 64〜4096（1024） |
| **Num Beams** | いくつの候補を比べて文を作るか。大きいほどよい文を選びやすく、小さいほど速く終わる | 1〜10（3） |

※ **large** のモデルは、初めて使うときに自動でダウンロードします。

※ 3 つの説明文は、[MetaViewer Panel](panel-meta-viewer.md) では、上から順に **caption**・**detailed**・**more_detailed** という名前で表示されます。

※ **Settings** の下の **Device Info** には、モデルを動かす装置が表示されます。**CUDA** は NVIDIA のグラフィックボード、**CPU** はグラフィックボードを使わずに動かすことを表します。

## 説明文が表示されないとき {#trouble data-alias="エラー 表示されない Error Collector not running or timed out unknown"}

**Error: Collector not running or timed out** と表示されるときは、次のどちらかです。

- florence Plugin がオフか、使うデータベースを選択していない：「[含まれているプラグイン](extension-florence.md#plugins)」の手順で、両方にチェックを付けます。
- モデルを準備している：少し待ってから **Re Preview** をクリックします。
