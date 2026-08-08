import flet as ft

from views.browser import ImageBrowser


async def main(page: ft.Page):
    browser = ImageBrowser(page)
    page.on_keyboard_event = browser.handle_keyboard
    page.add(browser.control)
    await browser.restore_last_folder()


ft.run(main)
