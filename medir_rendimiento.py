"""Benchmark de lectura del menú: sin login, sin POST y sin comprar."""
import argparse
import statistics
from html.parser import HTMLParser
from time import perf_counter
from urllib.parse import urljoin, urlsplit

import requests


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'script' and a.get('src'):
            self.urls.add(a['src'])
        elif tag == 'link' and a.get('rel') == 'stylesheet' and a.get('href'):
            self.urls.add(a['href'])


def measure(session, url):
    start = perf_counter()
    with session.get(url, timeout=(8, 90), stream=True, allow_redirects=False) as response:
        response.raise_for_status()
        if response.status_code != 200:
            raise RuntimeError(f'HTTP {response.status_code}: {url}')
        ttfb = response.elapsed.total_seconds() * 1000
        body = response.content
        elapsed = (perf_counter() - start) * 1000
        # Content-Length, cuando existe, es el tamaño transferido del cuerpo.
        length = response.headers.get('Content-Length', '?')
        encoding = response.headers.get('Content-Encoding', 'identity')
        timing = response.headers.get('Server-Timing', '-')
        print(f'{ttfb:8.0f} ms TTFB | {elapsed:8.0f} ms total | {length:>9} bytes | {encoding:8} | {timing:20} | {url}')
        return elapsed, body


def main():
    p = argparse.ArgumentParser()
    p.add_argument('url', nargs='?', default='https://sterakfood-igel.onrender.com/menu/')
    args = p.parse_args()
    origin = urlsplit(args.url)
    if origin.scheme != 'https' or origin.username or origin.password:
        p.error('Usar una URL HTTPS pública del menú, sin credenciales.')
    with requests.Session() as session:
        session.trust_env = False
        print('Primera respuesta y dos lecturas posteriores:')
        samples = [measure(session, args.url) for _ in range(3)]
        print(f'Mediana de las dos lecturas posteriores: {statistics.median(s[0] for s in samples[1:]):.0f} ms')
        parser = Assets()
        parser.feed(samples[-1][1].decode('utf-8', errors='replace'))
        print('Recursos CSS y JS del mismo origen (no mide renderizado del navegador):')
        for asset in sorted(parser.urls):
            url = urljoin(args.url, asset)
            target = urlsplit(url)
            if (target.scheme, target.netloc) == (origin.scheme, origin.netloc):
                measure(session, url)


if __name__ == '__main__':
    main()
