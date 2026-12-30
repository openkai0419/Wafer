title: ExifTool Preview Panel
lead: ファイルをドロップすると、撮影日時やカメラの設定など、書き込まれている情報をその場で確かめられます。実際の値を見ながら、記録する項目も選択できます。

## ExifTool Preview Panel の画面 {#screen data-alias="画面 見かた 表示 開く Use Key Value Edited keys Block"}

[メニュー](menu.md)の [**Panel › ExifTool Preview**](commands-panel.md#panel.toggle_exiftool_preview) を選択すると表示されます。ファイルをドロップすると、次のように表示されます。

- 点線の枠（1）：ファイルをドロップする所です。ドロップすると、ファイルの名前と項目の数が表示されます。
- 項目の表（2）：ファイルから読み取った情報です。**Key** が項目の名前、**Value** が値です。**Use** にチェックが付いている項目が、記録される項目です。
- **Edited keys**（3）：**Use** を変更して、まだ保存していない項目です。**State** の **Block** は記録しない、**Use** は記録するという意味です。ほかのファイルをドロップしても残ります。
- **Save**・**Revert**（4）：変更を保存するボタンと、保存していない変更をすべて取り消すボタンです。

![ExifTool Preview Panel。ファイルをドロップする点線の枠（1）、項目の表（2）、Edited keys（3）、Save と Revert（4）](exiftool_preview_screen)

## ファイルの情報を確かめる {#view data-alias="ドロップ 確認 見る 撮影日時 カメラ プレビュー"}

エクスプローラーなどから、点線の枠にファイルをドロップすると、サムネイルと、書き込まれている情報が表示されます。Wafer に追加していないファイルも確かめられます。

※ 表示されるのは、1 度に 1 つのファイルです。複数のファイルをドロップすると、そのうちの 1 つだけが表示されます。

※ 長い値は、先頭の 300 文字までが表示されます。

※ 動画など、[exiftool の対応拡張子](extension-exiftool.md#collector-exiftool)にないファイルの情報も確かめられますが、exiftool では記録されません。

※ ドロップしたファイルの情報は、表示されるだけで、記録されません。[バックグラウンドの収集](metadata.md)で記録された情報は、[MetaViewer Panel](panel-meta-viewer.md) の **exiftool** で見られます。

## 記録する項目を選択する {#keys data-alias="記録 項目 キー 除外 要らない Use Block Save Revert フィルタ Delete existing data Re-collect"}

[exiftool](extension-exiftool.md) で集める情報のうち、どの項目を記録するかを選択できます。

1. 点線の枠にファイルをドロップする
2. 記録しない項目の **Use** のチェックを外す

    変更した項目が **Edited keys** に並びます。

    ※ **Edited keys** の × をクリックすると、その項目の変更だけを取り消せます。

3. **Save** をクリックする
4. 確認の画面の **Save** をクリックする

    ※ **Delete existing data** に、初めからチェックが付いています。そのまま保存すると、外した項目の記録済みの情報も、すべてのデータベースから削除されます。残しておくときは、チェックを外します。

以降は、すべてのデータベースで、外した項目が記録されなくなります。

※ 外した項目を記録に戻すときは、**Use** にチェックを付けて **Save** をクリックします。確認の画面の **Re-collect** に初めからチェックが付いていて、そのまま保存すると、すべてのデータベースのファイルの情報を集め直します。

! **Delete existing data** で外した項目の情報を消すと、自分で変更した値も消えます。**Re-collect** で集め直すと、exiftool のどの項目も、自分で変更した値が上書きされます。どちらも元に戻せません。残したい値は、先に [MetaViewer Panel](panel-meta-viewer.md) で **Lock** します。くわしくは「[ファイル情報の収集](metadata.md#edit)」をご覧ください。

※ ほかのプラグインの項目は、[Metadata Filter Panel](panel-metadata-filter.md) で選択できます。そこで **Filter Mode** を **Blacklist** にしていても、ExifTool Preview Panel の **Use** は、チェックを付けた項目を記録するという意味のままです。くわしくは「[記録する項目を選ぶ](metadata.md#filter)」をご覧ください。

![項目の表で Use のチェックを外し、Save をクリックして、確認の画面で保存するところ](exiftool_preview_keys)
