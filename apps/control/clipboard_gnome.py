"""Synchronise new text selections with the connected OpenParsec owner."""
import os, socket, struct, threading, time, sys
os.environ['GDK_BACKEND']='x11'
import gi
gi.require_version('Gtk','3.0')
from gi.repository import Gtk, Gdk, GLib
from host_channel import receive, send

class Bridge:
    def __init__(self, selection=Gdk.SELECTION_CLIPBOARD):
        self.clip=Gtk.Clipboard.get(selection)
        self.clip.connect('owner-change', self.changed)
        self.sock=None
        self.owner=False
        self.generation=0
        self.last=None
    def connect(self, sock):
        self.sock=sock
        self.owner=False
        self.last=None
        self.generation+=1
    def message(self,sock,msg):
        if sock is not self.sock:return
        if 'state' in msg:
            active=any(g.get('owner') and g.get('connected') for g in msg['state'].get('guests',[]))
            if active!=self.owner:
                self.owner=active
                self.generation+=1
                self.last=None
        text=msg.get('clipboard')
        if self.owner and self.valid(text) and self.last!=text:
            self.generation+=1
            self.last=text
            self.clip.set_text(text,-1)
    @staticmethod
    def valid(text):
        return isinstance(text,str) and bool(text) and '\0' not in text and len(text.encode())<=524288
    def changed(self,clipboard,event):
        if not self.owner:return
        self.generation+=1
        clipboard.request_text(self.copied,self.generation)
    def copied(self,clipboard,text,generation):
        if not self.owner or generation!=self.generation or not self.valid(text) or text==self.last:return
        try:
            send(self.sock,{'clipboard':text})
            self.last=text
        except (ValueError,OSError):pass
    def follow(self):
        while True:
            try:
                with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sock:
                    sock.connect('/run/lowlatd/session')
                    if struct.unpack('3i',sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]!=0:
                        raise PermissionError()
                    send(sock,{'version':1,'role':'tray','can':['clipboard']})
                    GLib.idle_add(self.connect,sock)
                    while True:
                        msg=receive(sock)
                        if isinstance(msg,dict):GLib.idle_add(self.message,sock,msg)
            except (OSError,ValueError,EOFError):pass
            GLib.idle_add(self.connect,None)
            time.sleep(2)

if __name__=='__main__':
    bridge=Bridge()
    threading.Thread(target=bridge.follow,daemon=True).start()
    Gtk.main()
