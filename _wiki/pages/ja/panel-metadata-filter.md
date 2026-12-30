title: Metadata Filter Panel
lead: ファイルから収集する情報のうち、記録する項目をプラグインごとに選択します。使わない項目を記録しないようにして、MetaViewer Panel を見やすくできます。

## Metadata Filter Panel の画面 {#screen .stack data-alias="画面 見かた 開く 表示 歯車 タブ Filter Mode Check All Filter keys Reload counts Save Revert Count Key Block Use 値の例"}

[MetaViewer Panel](panel-meta-viewer.md) の右上の歯車をクリックするか、[メニュー](menu.md)の [**Widgets › Metadata Filter**](commands-widgets.md#setting.metadata_filter) を選択すると表示されます。もう一度同じ操作をすると閉じます。

- タブ（1）：[情報を収集する](metadata.md)プラグインごとに分かれています。自分で付けたマークがあるときは **mark** のタブも、trip.place のように項目名に「.」を入れて追加したタグ・メタデータがあるときは **trip** のタブも並びます。
- **Filter Mode**（2）：チェックを付けた項目を記録するか、記録しないかを選択します。
- **Check All**（3）：すべての項目にチェックを付けます。すべてにチェックが付いているときは **Uncheck All** になり、すべて外します。
- **Filter keys...**（4）：入力した文字を含む項目だけを表示します。**Check All** の対象も、表示している項目だけになります。
- 項目の一覧（5）：**Key** は項目名、**Count** は記録されている値の数です（すべてのデータベースの合計）。
- 値の例（6）：一覧で項目をクリックすると、その項目に記録されている値が 20 件まで表示されます。
- **Save**・**Revert**（7）：**Save** は、すべてのタブの変更を保存します。**Revert** は、まだ保存していない変更をすべて取り消します。

※ **Key** か **Count** をクリックすると、項目をソートできます。右上の回転矢印のアイコンをクリックすると、**Count** を数え直します。

![Metadata Filter Panel。プラグインのタブ（1）、Filter Mode（2）、Check All（3）、Filter keys...（4）、項目の一覧（5）、値の例（6）、Save と Revert（7）](mfilter_screen)

## 記録しない項目を選択する {#block data-alias="除外 記録しない 要らない 不要 Blacklist Block ブラックリスト 消す 減らす"}

1. プラグインのタブをクリックする
2. **Filter Mode** が **Blacklist (block selected)** になっていることを確かめる
3. 記録しない項目の **Block** にチェックを付ける

    ※ Ctrl キーや Shift キーを押しながら複数の行をクリックし、そのどれかにチェックを付けると、選択した行すべてに付きます。

4. **Save** をクリックする
5. 確認の画面の **Save** をクリックする

    ※ **Delete existing filtered data** に初めからチェックが付いていて、記録しない項目の情報は、すべてのデータベースから消えます。残すときは、チェックを外します。

以降は、チェックを付けた項目が記録されなくなります。

※ 設定は、すべてのデータベースで共通です。[Search Panel](panel-search.md) の **Filter** とは別の設定です。

## 記録する項目だけを選択する {#use data-alias="必要 だけ 残す Whitelist Use ホワイトリスト"}

**Filter Mode** で **Whitelist (use selected only)** を選択すると、**Use** にチェックを付けた項目だけが記録されるようになります。新しい項目が見つかっても、記録されず、一覧にも表示されません。

※ 切り替えると、チェックの有無が逆になります。チェックの意味も逆になるので、一覧に並んでいる項目のうち、記録される項目は変わりません。

※ Whitelist では、確認の画面の **Delete existing filtered data** で情報を消した項目は、一覧からも消えます。もう一度記録するときは、**Filter Mode** を **Blacklist (block selected)** に戻して **Save** をクリックし、確認の画面で **Re-collect** にチェックを付けて保存します。すべての項目が記録されるので、収集が終わったら、もう一度選択し直します。

※ 手順について、くわしくは「[ファイル情報の収集](metadata.md#filter)」をご覧ください。

![MetaViewer Panel の歯車で Metadata Filter Panel を表示し、プラグインのタブで Whitelist を選択し、Uncheck All のあと項目の Use にチェックを付けて保存するところ](meta_filter)

## 記録した情報を消す・収集し直す {#apply data-alias="確認 削除 再収集 Delete existing filtered data Re-collect Targets Metadata Filter Manager 戻す 復活"}

**Save** をクリックすると表示される確認の画面で、すでに記録した情報をどうするかを選択できます。記録しない項目を増やしたときは **Delete existing filtered data** に、記録する項目を増やしたときは **Re-collect** に、初めからチェックが付いています。

| 項目 | チェックを付けて保存すると |
|---|---|
| **Delete existing filtered data** | 設定を変えたプラグインの記録しない項目の情報を、すべてのデータベースから消す |
| **Re-collect** | 設定を変えたプラグインの情報を、すべてのデータベースで収集し直す |

! プラグインが収集した情報は、自分で変更した値も、**Delete existing filtered data** で消え、**Re-collect** で上書きされます。どちらも元に戻せません。残したい値は、先に [MetaViewer Panel](panel-meta-viewer.md) で **Lock** します。くわしくは「[ファイル情報の収集](metadata.md#edit)」をご覧ください。

! **mark** など、自分で付けたもののタブで **Delete existing filtered data** を使うと、記録しない項目にしたマークやタグ・メタデータが、すべてのデータベースから消えます。収集し直しても戻りません。

※ 確認の画面の **Targets** には、設定を変えたプラグインが並びます。「parser (delete only)」と表示されたプラグインは、**Re-collect** では収集し直されません。メニューの [**Selection › Recollect › All Databases › Specific collector**](commands-selection.md#file.recollect.all_db.reset_prefix) で、そのプラグインを選択して収集し直してください。「no collector (delete only)」と表示されたものは、収集し直せません。

※ どちらのチェックも外して保存すると、すでに記録した情報はそのまま残り、これから収集する情報にだけ設定が反映されます。
