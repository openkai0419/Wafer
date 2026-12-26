title: RenamePlugin
lead: Batch Renamer Panel で、ファイルの名前を組み立てる列の種類を増やすプラグインです。
alias: リネーム 名前 変更 プラグイン

## 役割 {#role data-alias="役割 グループ 名前 リネーム 部品 列 増える"}

RenamePlugin は、「Viewer の特定のパネルに機能を足すもの」のグループに入る種類で、[Batch Renamer Panel](panel-batch-renamer.md) で名前に入れる文字を作ります。連番や日時などは、最初から使えます。RenamePlugin の入った拡張機能をインストールすると、名前に入れられるものがさらに増えます。

※ ほかの種類とグループについて、くわしくは「[種類の一覧](kinds.md)」をご覧ください。

## 使われる場所 {#where data-alias="Batch Renamer ＋ 列 追加 メニュー Sequential Fixed"}

Batch Renamer Panel にファイルを追加し、列の表の ＋ をクリックすると、**Name** や **Fixed** などの RenamePlugin がメニューに並びます。選択すると、その列が加わります。

![Batch Renamer Panel の ＋ のメニュー。Name や Fixed などの RenamePlugin が並ぶ](kind_rename)

※ 列を使って名前を変更する手順について、くわしくは「[新しい名前を組み立てる](panel-batch-renamer.md#build)」をご覧ください。

## プラグインの使われ方 {#use data-alias="Rename Order 順番 Order 並び"}

オンになっている RenamePlugin が、すべて ＋ のメニューに並びます。同じ種類の列を、いくつも加えられます。

拡張機能の RenamePlugin がメニューに並ぶ順番は、[Plugin Manager Panel](panel-plugin-manager.md) の **Order** Tab の **Rename Order** で変更できます。Wafer に最初から入っている RenamePlugin は、いつも上に並びます。

## この種類のプラグイン {#plugins data-alias="Name Fixed Sequential Datetime Meta Raw Random 組み込み"}

Wafer に最初から入っている RenamePlugin です。いつもオンで、オフにはできません。

| 名前 | 概要 |
|---|---|
| Name | 今の名前（拡張子を除く） |
| Fixed | 決まった文字 |
| Sequential | 連番 |
| Datetime | 日時 |
| Meta (Raw) | 収集した情報の値 |
| Random | でたらめな文字 |

※ それぞれの設定について、くわしくは「[列の種類](panel-batch-renamer.md#columns)」をご覧ください。

※ RenamePlugin は自分でも作成できます。くわしくは「[プラグインの作成](dev-plugin.md#kinds)」をご覧ください。
