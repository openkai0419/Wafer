title: animated
lead: GridViewer Panel と FileViewer Panel で、GIF などのアニメーション画像を再生できます。GridViewer Panel では並んだまま動くので、1 つずつ開かなくても、動きを見て探せます。
alias: アニメーション画像 アニメ GIF APNG WebP 動く画像 再生 動かない おすすめ 使いどころ

## 含まれているプラグイン {#plugins data-alias="プラグイン 種類 一覧"}

animated をインストールすると、次の 3 つのプラグインが加わります。

※ それぞれのオンとオフは、[Plugin Manager Panel](panel-plugin-manager.md) で切り替えられます。くわしくは「[プラグインを有効にする](extensions.md#manager)」をご覧ください。

| 種類 | 名前 |
|---|---|
| [GridPlugin](kind-grid.md) | [animated](#grid-animated) |
| [ViewerPlugin](kind-viewer.md) | [animated](#viewer-animated) |
| [CommandPlugin](kind-command.md) | [Widgets › Animated](#command-widgets-animated) |

## インストールするもの {#install data-alias="pillow ダウンロード パッケージ"}

インストールすると、次のものを取得します。

| 名前 | 種類 | 取得元 | 使いみち |
|---|---|---|---|
| pillow 13.0.0 | Python のパッケージ | [PyPI](https://pypi.org/project/pillow/) | APNG の読み込み |

※ くわしくは「[拡張機能のインストール](extensions.md#install)」をご覧ください。

## GridPlugin {#grid data-alias="グリッド セル プレビュー"}

### animated {#grid-animated data-default="オン" data-alias="GridViewer セル 自動再生"}

#### 概要 {#grid-animated-summary}

[GridViewer Panel](panel-grid.md) のセルの中で、アニメーション画像を再生できるようにします。クリックやカーソルの操作をしなくても、画面に表示されているアニメーション画像がすべて動きます。

![GridViewer Panel に並んだアニメーション画像が、セルの中で同時に動いているところ](ext_animated_grid)

#### 対応拡張子 {#grid-animated-files}

.gif .apng .webp

※ 1 回だけ再生するように作られた GIF と、拡張子が .png の APNG は、最初のコマだけが表示されます。APNG は、拡張子を .apng に変更すると再生できます。

※ ZIP ファイルの中のアニメーション画像は、[zip](extension-zip.md) もインストールすると再生できます。

#### できること {#grid-animated-actions}

- 読み込みが終わるまではサムネイルを表示し、終わると再生を始めます。
- 最後のコマまで進むと、最初から繰り返します。
- スクロールして画面から外れると止まり、また表示されると再生します。
- 再生したアニメーション画像はメモリに残るので、次に表示したときは、読み込みを待たずに動きます。残しておく量の上限は、メニューの [**Widgets › Animated › Cache Limit...**](commands-widgets-animated.md#aview.cache_limit) で変更できます。

## ViewerPlugin {#viewer data-alias="ビューア 再生"}

### animated {#viewer-animated data-default="オン" data-alias="FileViewer 繰り返し Contain Cover"}

#### 概要 {#viewer-animated-summary}

[FileViewer Panel](panel-content-viewer.md) で、アニメーション画像を再生できるようにします。ファイルを開くと再生が始まり、最後のコマまで進むと、最初から繰り返します。

![FileViewer Panel でアニメーション画像を再生しているところ](ext_animated_viewer)

#### 対応拡張子 {#viewer-animated-files}

.gif .apng .webp

※ 1 回だけ再生するように作られた GIF と、拡張子が .png の APNG は、最初のコマだけが表示されます。APNG は、拡張子を .apng に変更すると再生できます。

※ ZIP ファイルの中のアニメーション画像は、[zip](extension-zip.md) もインストールすると再生できます。

#### できること {#viewer-animated-actions}

- 初期設定では、画像の全体が収まるサイズで表示します。
- 右ボタンを押したままクリックすると、画像の全体をパネルに収めるか、パネルいっぱいに広げるかを切り替えられます。いっぱいに広げると、はみ出した部分は切れて表示されます。右ボタンを押したままのクリックには [Contain/Cover Command](commands-widgets-animated.md#aview.toggle_fit_mode) が割り当てられています。
- 選択した表示は、ほかのアニメーション画像にも使われ、次に起動したときも残ります。

※ マウスの操作は変更できます。くわしくは「[操作の割り当て](bindings.md)」をご覧ください。

## CommandPlugin {#command data-alias="コマンド メニュー"}

### Widgets › Animated {#command-widgets-animated data-default="オン" data-alias="Widgets/Animated Contain Cover Cache Limit キャッシュ"}

#### 概要 {#command-widgets-animated-summary}

アニメーション画像の表示のしかたと、メモリに残しておく量の上限を、メニューから変更できるようにします。

#### 追加されるもの {#command-widgets-animated-adds}

[メニュー](menu.md)の [**Widgets › Animated**](commands-widgets-animated.md) から、次の 2 つの項目を選択できます。

| ラベル | 項目 |
|---|---|
| Animated Viewer | [Contain/Cover](commands-widgets-animated.md#aview.toggle_fit_mode)<br>[Cache Limit...](commands-widgets-animated.md#aview.cache_limit) |

#### できること {#command-widgets-animated-actions}

- [Contain/Cover](commands-widgets-animated.md#aview.toggle_fit_mode) で、[FileViewer Panel](panel-content-viewer.md) のアニメーション画像を、パネルに収めるか、パネルいっぱいに広げるかを切り替えられます。
- [Cache Limit...](commands-widgets-animated.md#aview.cache_limit) で、読み込んだアニメーション画像をメモリに残しておく量の上限を変更できます。[GridViewer Panel](panel-grid.md) と FileViewer Panel の両方に効きます。
