title: RenamePlugin
lead: Batch Renamer Panel で、ファイルの名前を組み立てる列の種類を増やすプラグインです。
alias: リネーム 名前 変更 プラグイン

## 役割 {#role data-alias="役割 グループ 名前 リネーム 部品 列 増える"}

RenamePlugin は、「Viewer の特定のパネルに機能を足すもの」のグループに入る種類で、[Batch Renamer Panel](panel-batch-renamer.md) で名前に入れる文字を作ります。連番や日時などは、最初から使えます。[RenamePlugin を作成する](dev-plugin.md#kinds)と、名前に入れられるものを増やせます。

※ ほかの種類とグループについて、くわしくは「[種類の一覧](kinds.md)」をご覧ください。

## 使われる場所 {#where data-alias="Batch Renamer ＋ 列 追加 メニュー Sequential Fixed"}

Batch Renamer Panel にファイルを追加し、列の表の ＋ をクリックすると、**Name** や **Fixed** などの RenamePlugin がメニューに並びます。選択すると、その列が加わります。

![Batch Renamer Panel の ＋ のメニュー。Name や Fixed などの RenamePlugin が並ぶ](kind_rename)

※ 列を使って名前を変更する手順について、くわしくは「[新しい名前を組み立てる](panel-batch-renamer.md#build)」をご覧ください。

## プラグインの使われ方 {#use data-alias="Rename Order 順番 Order 並び"}

オンになっている RenamePlugin が、すべて ＋ のメニューに並びます。同じ種類の列を、いくつも加えられます。

自分で作成した RenamePlugin は、組み込みの RenamePlugin の下に並びます。いくつも作成したときの順番は、[Plugin Manager Panel](panel-plugin-manager.md#order) の **Order** Tab の **Rename Order** で変更できます。

※ **Rename Order** は、自分で作成した RenamePlugin がオンのときだけ表示されます。

## この種類のプラグイン {#plugins data-alias="Name Fixed Sequential Datetime Meta Raw Random 組み込み"}

今ある RenamePlugin は、すべて Wafer に組み込まれています。

| 名前 | 拡張機能 | 初期設定 | 概要 |
|---|---|---|---|
| Name | 組み込み | いつもオン | 今の名前（拡張子を除く） |
| Fixed | 組み込み | いつもオン | 決まった文字 |
| Sequential | 組み込み | いつもオン | 連番 |
| Datetime | 組み込み | いつもオン | 日時 |
| Meta (Raw) | 組み込み | いつもオン | 収集した情報の値 |
| Random | 組み込み | いつもオン | でたらめな文字 |

※ それぞれの設定について、くわしくは「[列の種類](panel-batch-renamer.md#columns)」をご覧ください。
