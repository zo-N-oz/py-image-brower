import asyncio
from pathlib import Path

import flet as ft

from models import (
    computer_roots,
    find_directories,
    find_images,
    load_image_preview,
    load_last_directory,
    save_last_directory,
)


class ImageBrowser:
    def __init__(self, page: ft.Page):
        self._page = page
        self._images: list[Path] = []
        self._selected: Path | None = None
        self._current_folder: Path | None = None
        self._position = "bottom"
        self._show_browser = True
        self._extract_embedded_jpeg = False
        self._image_previews: dict[Path, bytes] = {}
        self._load_token = 0
        self._folder_label = ft.Text("Select a folder in the browser")
        self._preview = ft.Container(content=ft.Text("Select a folder containing images."), expand=True)
        self._viewer_host = ft.Container(expand=True)
        self._root = ft.Column(expand=True)
        self._rebuild()

    @property
    def control(self):
        return self._root

    async def restore_last_folder(self) -> None:
        folder = await asyncio.to_thread(load_last_directory)
        if folder is not None:
            await self.open_folder(folder)

    def toggle_browser(self, _event) -> None:
        self._show_browser = not self._show_browser
        self._rebuild()
        self._page.update()

    def change_position(self, position: str) -> None:
        self._position = position
        self._viewer_host.content = self._viewer()
        self._page.update()

    async def open_folder(self, folder: Path, node=None, expanded: bool = False) -> None:
        self._load_token += 1
        token = self._load_token
        self._current_folder = folder
        self._folder_label.value = str(folder)
        self._images = await asyncio.to_thread(find_images, folder)
        self._image_previews = {}
        self._selected = self._images[0] if self._images else None
        await asyncio.to_thread(save_last_directory, folder)

        if expanded and node is not None and not node.controls:
            children = await asyncio.to_thread(find_directories, folder)
            node.controls = [self._folder_node(child) for child in children]

        self._preview.content = ft.Text("Loading previews…") if self._images else ft.Text("No supported image files in this folder.")
        self._viewer_host.content = self._viewer()
        self._page.update()

        await self._load_image_previews(token)
        if token != self._load_token:
            return
        await self._set_preview()
        self._viewer_host.content = self._viewer()
        self._page.update()

    async def _load_image_previews(self, token: int) -> None:
        results = await asyncio.gather(
            *(
                asyncio.to_thread(load_image_preview, image_path, self._extract_embedded_jpeg)
                for image_path in self._images
            ),
            return_exceptions=True,
        )
        if token != self._load_token:
            return
        self._image_previews = {
            image_path: result
            for image_path, result in zip(self._images, results)
            if isinstance(result, bytes)
        }

    async def select_image(self, image_path: Path) -> None:
        self._selected = image_path
        await self._set_preview()
        self._page.update(self._preview)

    async def handle_keyboard(self, event: ft.KeyboardEvent) -> None:
        if event.ctrl or event.alt or event.meta or self._selected not in self._images:
            return
        current_index = self._images.index(self._selected)
        if event.key in {"Arrow Left", "Left"} and current_index > 0:
            await self.select_image(self._images[current_index - 1])
        elif event.key in {"Arrow Right", "Right"} and current_index < len(self._images) - 1:
            await self.select_image(self._images[current_index + 1])

    async def set_raw_preview_mode(self, extract_embedded: bool) -> None:
        if self._extract_embedded_jpeg == extract_embedded:
            return
        self._extract_embedded_jpeg = extract_embedded
        if self._current_folder is not None:
            await self.open_folder(self._current_folder)

    async def _set_preview(self) -> None:
        if self._selected is None:
            self._preview.content = ft.Text("No supported image files in this folder.")
            return
        source = self._image_previews.get(self._selected)
        if source is None:
            self._preview.content = ft.Text(f"Loading {self._selected.name}…")
            self._page.update(self._preview)
            try:
                source = await asyncio.to_thread(
                    load_image_preview,
                    self._selected,
                    self._extract_embedded_jpeg,
                )
            except Exception:
                self._preview.content = ft.Text(f"Cannot preview {self._selected.name}")
                return
            self._image_previews[self._selected] = source
        self._preview.content = ft.Image(
            src=source,
            fit=ft.BoxFit.CONTAIN,
            expand=True,
            error_content=ft.Text(f"Cannot preview {self._selected.name}"),
        )

    def _folder_node(self, folder: Path):
        async def handle_change(event) -> None:
            await self.open_folder(folder, event.control, str(event.data).lower() == "true")

        return ft.ExpansionTile(
            title=folder.name or str(folder),
            leading=ft.Icons.FOLDER,
            controls=[],
            on_change=handle_change,
        )

    def _directory_browser(self):
        return ft.Container(
            content=ft.ListView(controls=[self._folder_node(root) for root in computer_roots()], expand=True),
            width=280,
            expand=True,
        )

    def _filmstrip_item(self, image_path: Path):
        async def handle_click(_event) -> None:
            await self.select_image(image_path)

        source = self._image_previews.get(image_path)
        content = (
            ft.Image(src=source, fit=ft.BoxFit.COVER, width=96, height=72)
            if source is not None
            else ft.Text(f"Loading {image_path.name}…")
        )
        return ft.Container(content=content, on_click=handle_click)

    def _filmstrip(self):
        thumbnails = [self._filmstrip_item(image_path) for image_path in self._images]
        if not thumbnails:
            return ft.Container(content=ft.Text("No images to display."))
        if self._position in {"top", "bottom"}:
            return ft.Row(controls=thumbnails, scroll=ft.ScrollMode.ADAPTIVE, height=84)
        return ft.Column(controls=thumbnails, scroll=ft.ScrollMode.ADAPTIVE, width=108, expand=True)

    def _menu(self):
        async def use_decoded_raw(_event) -> None:
            await self.set_raw_preview_mode(False)

        async def use_embedded_jpeg(_event) -> None:
            await self.set_raw_preview_mode(True)

        return ft.MenuBar(
            controls=[
                ft.SubmenuButton(
                    content="View",
                    controls=[
                        ft.MenuItemButton(
                            content="Hide folder browser" if self._show_browser else "Show folder browser",
                            on_click=self.toggle_browser,
                        ),
                    ],
                ),
                ft.SubmenuButton(
                    content="Filmstrip",
                    controls=[
                        ft.MenuItemButton(content="Top", on_click=lambda _event: self.change_position("top")),
                        ft.MenuItemButton(content="Bottom", on_click=lambda _event: self.change_position("bottom")),
                        ft.MenuItemButton(content="Left", on_click=lambda _event: self.change_position("left")),
                        ft.MenuItemButton(content="Right", on_click=lambda _event: self.change_position("right")),
                    ],
                ),
                ft.SubmenuButton(
                    content="RAW preview",
                    controls=[
                        ft.MenuItemButton(content="Decode RAW", on_click=use_decoded_raw),
                        ft.MenuItemButton(content="Extract embedded JPEG", on_click=use_embedded_jpeg),
                    ],
                ),
            ]
        )

    def _viewer(self):
        header = ft.Column(controls=[self._menu(), self._folder_label])
        preview_area = ft.Container(content=self._preview, expand=True)
        filmstrip = self._filmstrip()
        if self._position == "top":
            return ft.Column(controls=[header, filmstrip, preview_area], expand=True)
        if self._position == "bottom":
            return ft.Column(controls=[header, preview_area, filmstrip], expand=True)
        if self._position == "left":
            return ft.Row(controls=[filmstrip, ft.Column(controls=[header, preview_area], expand=True)], expand=True)
        return ft.Row(controls=[ft.Column(controls=[header, preview_area], expand=True), filmstrip], expand=True)

    def _rebuild(self) -> None:
        self._viewer_host.content = self._viewer()
        self._root.controls = (
            [ft.Row(controls=[self._directory_browser(), self._viewer_host], expand=True)]
            if self._show_browser
            else [self._viewer_host]
        )
