title: image
lead: JPEG・PNG などの画像を、元の画質のまま表示できます。細かいところまではっきり見えるので、サムネイルで見比べたり、拡大して確かめたりしながら画像を選べます。
alias: 画像 写真 JPEG JPG PNG BMP GIF WebP 高画質 きれい ぼやける ぼける 粗い おすすめ 使いどころ

## 含まれているプラグイン {#plugins data-alias="プラグイン 種類 一覧"}

image をインストールすると、次のプラグインが加わります。

※ オンとオフは、[Plugin Manager Panel](panel-plugin-manager.md) で切り替えられます。くわしくは「[プラグインを有効にする](extensions.md#manager)」をご覧ください。

| 種類 | 名前 |
|---|---|
| [LoaderPlugin](kind-imageloader.md) | [image](#loader-image) |

## インストールするもの {#install data-alias="numpy pillow opencv ダウンロード パッケージ"}

インストールすると、次の 3 つを取得します。

| 名前 | 種類 | 取得元 | 使いみち |
|---|---|---|---|
| opencv-python 4.13.0.92 | Python のパッケージ | [PyPI](https://pypi.org/project/opencv-python/) | 画像の読み込みと縮小 |
| numpy 2.2 以降の 2 系 | Python のパッケージ | [PyPI](https://pypi.org/project/numpy/) | 読み込んだ画像の処理 |
| pillow 13.0.0 | Python のパッケージ | [PyPI](https://pypi.org/project/pillow/) | opencv-python で読み込めない画像の読み込み |

※ くわしくは「[拡張機能のインストール](extensions.md#install)」をご覧ください。

## LoaderPlugin {#loader data-alias="読み込み ローダー"}

### image {#loader-image data-default="オン" data-alias="サムネイル 元の画像 画質"}

#### 概要 {#loader-image-summary}

画像を、Windows のサムネイルではなく、元の画像から読み込めるようにします。[FileViewer Panel](panel-content-viewer.md) には元の画質のまま表示され、[GridViewer Panel](panel-grid.md) のサムネイルも元の画像から作られます。

次の画像は、左がインストールする前、右がインストールした後の FileViewer Panel です。

![FileViewer Panel に表示した同じフクロウの写真。左はインストールする前で Windows のサムネイル、右はインストールした後で、羽の模様まではっきり見える](ext_image_viewer)

#### 対応拡張子 {#loader-image-files}

.jpg .jpeg .png .bmp .gif .webp

※ アニメーション画像は、最初のコマが表示されます。動く GIF・WebP は、[animated](extension-animated.md) もインストールすると再生できます。

※ ZIP ファイルの中の画像は、[zip](extension-zip.md) もインストールすると表示できます。

#### できること {#loader-image-actions}

- [FileViewer Panel](panel-content-viewer.md) で画像を拡大しても、元の画質のまま表示されます。拡大・縮小や移動の操作について、くわしくは「[ファイルの種類ごとの表示](view.md#types)」をご覧ください。
- [GridViewer Panel](panel-grid.md) のサムネイルを大きくしても、はっきり表示されます。
- [WebUI](webui-browse.md) と [Batch Renamer Panel](panel-batch-renamer.md) のサムネイルにも使われます。
- [color](extension-color.md)・[wd14](extension-wd14.md)・[florence](extension-florence.md) が、色・タグ・説明文を記録するために画像を読み込むときにも使われます。
