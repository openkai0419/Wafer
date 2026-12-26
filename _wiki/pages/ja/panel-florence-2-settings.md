title: Florence-2 Settings Panel
lead: AI が作る画像の説明文の種類や、使うモデルを変更します。ファイル 1 つで説明文を試してから、設定を保存できます。

## Florence-2 Settings Panel の画面 {#screen data-alias="画面 見かた Preview Settings Device Info Re Preview"}

AI が画像の説明文を作る拡張機能 [florence](extension-florence.md) の画面です。[メニュー](menu.md)の [**Panel › Florence-2 Settings**](commands-panel.md#panel.toggle_florence-2_settings) を選択すると表示されます。

- プレビュー（1）：Florence-2 Settings Panel にドロップしたファイルです。
- 説明文（2）：ドロップしたファイルの説明文です。**Settings** の設定で、どんな説明文が作られるかを試せます。
- **Settings**（3）：モデルや、作る説明文の設定です。

![Florence-2 Settings Panel。プレビュー（1）、説明文（2）、Settings（3）](florence_screen)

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

    ※ 初めは、両方にチェックが付いています。そのまま進むと、記録した説明文をすべて消して、新しい設定で作り直します。

    ※ **Delete existing Florence data** は、AI が作った説明文を、すべてのデータベースからすべて消します。これだけにチェックを付けると、説明文は消えたままになります。

    ※ **Re-collect** だけにチェックを付けると、消さずに、新しい設定で説明文を作り直します。**Tasks** で外した種類の前の説明文は残ります。

    ※ 前の説明文をそのまま残すときは、両方のチェックを外します。新しい設定は、これから作る説明文に使われます。

3. 確認の画面の **Save** をクリックする

設定は、すべてのデータベースに反映されます。

! 消した説明文は、元に戻せません。florence Plugin がオフのときや、florence Plugin を使わないデータベースでは、作り直されず、消えたままになります。つながっていない外付けドライブなどのファイルの説明文も消え、つなぎ直しても自動では作り直されないので、先にドライブをつないでください。説明文を自分で変更していたときは、その説明文も **Delete existing Florence data** で消え、**Re-collect** で上書きされます。残したい説明文は、先に [MetaViewer Panel](panel-meta-viewer.md) で **Lock** します。くわしくは「[値を変更する・上書きされないようにする](metadata.md#edit)」をご覧ください。

※ 自分で追加したタグ・メタデータと、マークは消えません。

※ ファイルが多いと、作り直しに時間がかかります。

※ **Revert** をクリックすると、最後に保存した設定に戻ります。**Reset Defaults** をクリックすると、初期設定になります。初期設定を使うときは、続けて **Save** をクリックします。

## 設定の項目 {#settings data-alias="項目 一覧 Model base large Tasks CAPTION DETAILED_CAPTION MORE_DETAILED_CAPTION Max Tokens Num Beams Device Info"}

| 項目 | 設定すること |
|---|---|
| **Model** | 説明文を作るモデル。**large** はより正確だが、時間とメモリが多く要る。初期設定は **base** |
| **Tasks** | 作る説明文。**CAPTION** は短い文、**DETAILED_CAPTION** はくわしい文、**MORE_DETAILED_CAPTION** はいちばんくわしい文。減らすほど速く終わる。初期設定では、すべてオン |
| **Max Tokens** | 1 つの説明文の長さの上限。単位は、文字ではなくトークン（単語や、その一部）。文が途中で切れるときに大きくする。64〜4096 で、初期設定は 1024 |
| **Num Beams** | いくつの候補を比べて文を作るか。大きいほどよい文を選びやすく、小さいほど速く終わる。1〜10 で、初期設定は 3 |

※ **large** のモデルは、初めて使うときに自動でダウンロードします。

※ 3 つの説明文は、[MetaViewer Panel](panel-meta-viewer.md) では、上から順に **caption**・**detailed**・**more_detailed** という名前で表示されます。

※ **Settings** の下の **Device Info** には、モデルを動かす装置が表示されます。**CUDA** は NVIDIA のグラフィックボード、**CPU** はグラフィックボードを使わずに動かすことを表します。

## 説明文が表示されないとき {#trouble data-alias="エラー 表示されない Error Collector not running or timed out unknown"}

**Error: Collector not running or timed out** と表示されるときは、次のどちらかです。

- florence Plugin がオフか、使うデータベースを選択していない：「[含まれているプラグイン](extension-florence.md#plugins)」の手順で、両方にチェックを付けます。
- モデルを準備している：少し待ってから **Re Preview** をクリックします。**large** を初めて使うときは、モデルをダウンロードするので、時間がかかります。
