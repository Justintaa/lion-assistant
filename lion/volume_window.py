"""A small window with a slider for how loud Lion talks."""
import tkinter as tk

from .voice_volume import load_volume, save_volume


def open_volume_window():
    """Show the slider. Every move is saved, and Lion uses it the next time it talks."""
    window = tk.Tk()                               # make the window
    window.title("Lion voice volume")
    window.geometry("300x90")                      # width x height
    window.resizable(False, False)
    window.attributes("-topmost", True)            # keep it above other windows

    slider = tk.Scale(window, from_=0, to=100, orient="horizontal", length=260)
    slider.set(load_volume())
    slider.config(command=lambda value: save_volume(int(value)))
    slider.pack(pady=15)                           # put it in the window

    window.mainloop()                              # keep it open until you close it