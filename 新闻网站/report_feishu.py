"""Optional Feishu Docx publisher for trusted server-side integrations.

No automatic publishing, stored access tokens, or user-provided endpoint. The
caller supplies a short-lived token and a pre-authorized folder on each call.
"""
import base64
import re
import time
from urllib.parse import quote

from bs4 import BeautifulSoup
from bs4.element import Comment, NavigableString
import requests


class PublishError(RuntimeError):
    """After a partial write the document id lets the operator inspect the draft."""


def _text(elements):
    return {'block_type': 2, 'text': {'elements': elements}}


def _run(content, link=''):
    run = {'content': content}
    if link:
        run['text_element_style'] = {'link': {'url': quote(link, safe='')}}
    return {'text_run': run}


def _elements(node):
    """Styled spans stay on their paragraph's line, and links stay clickable."""
    lines = [[]]

    def walk(item, link):
        if isinstance(item, NavigableString):
            if not isinstance(item, Comment):
                lines[-1].append((str(item), link))
            return
        block = item.name in ('p', 'li', 'div', 'h1', 'h2', 'h3', 'br')
        if block:
            lines.append([])
        href = item.get('href', '') if item.name == 'a' else ''
        if href.startswith(('https://', 'http://')):
            link = href
        for child in item.children:
            walk(child, link)
        if block:
            lines.append([])

    walk(node, '')
    elements = []
    for line in lines:
        if not ''.join(value for value, _ in line).strip():
            continue
        line[0] = (line[0][0].lstrip(), line[0][1])
        line[-1] = (line[-1][0].rstrip(), line[-1][1])
        if elements:
            elements.append(_run('\n'))
        elements.extend(_run(value, link) for value, link in line if value)
    return elements


class Publisher:
    def __init__(self, token, session=None):
        if not token:
            raise ValueError('Missing Feishu access token')
        self._token = token
        self._session = session or requests.Session()
        self.document_id = ''
        self._last = 0.0

    def _send(self, method, path, **kwargs):
        # Serialize writes, never retry a non-idempotent create after a timeout.
        wait = self._last + .4 - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()
        try:
            response = self._session.request(method, 'https://open.feishu.cn/open-apis/' + path,
                                             headers={'Authorization': 'Bearer ' + self._token},
                                             timeout=(5, 30), allow_redirects=False, **kwargs)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or payload.get('code') != 0:
                raise ValueError('Invalid API result')
            return payload['data']
        except (requests.RequestException, ValueError, KeyError):
            raise PublishError('飞书写入失败，请检查权限及已创建的草稿 ' + self.document_id) from None

    def _block(self, parent):
        return 'docx/v1/documents/' + quote(self.document_id, safe='') + '/blocks/' + quote(parent, safe='')

    def _append(self, parent, block):
        data = self._send('POST', self._block(parent) + '/children', json={'children': [block], 'index': -1})
        return data['children'][0]

    def _image(self, parent, content, caption):
        image = self._append(parent, {'block_type': 27, 'image': {}})
        block = image['block_id']
        upload = self._send('POST', 'drive/v1/medias/upload_all',
                            data={'file_name': 'chart.png', 'parent_type': 'docx_image',
                                  'parent_node': block, 'size': str(len(content))},
                            files={'file': ('chart.png', content, 'image/png')})
        change = {'token': upload['file_token']}
        if caption:
            change['caption'] = {'content': caption[:120]}
        self._send('PATCH', self._block(block), json={'replace_image': change})

    def _cell(self, parent, cell):
        # The HTML renderer stores the same caption in alt and in a sibling paragraph.
        for img in cell.find_all('img'):
            chart = img.get('src', '')
            if not chart.startswith('data:image/png;base64,'):
                raise PublishError('仅接受内嵌 PNG 图表')
            caption = img.get('alt', '').strip()
            following = img.parent.find_next_sibling('p')
            if following and following.get_text(strip=True) == caption:
                following.decompose()
        elements = _elements(cell)
        if elements:
            self._append(parent, _text(elements))
        for img in cell.find_all('img'):
            content = base64.b64decode(img['src'].split(',', 1)[1], validate=True)
            if not content.startswith(b'\x89PNG\r\n\x1a\n'):
                raise PublishError('图表不是有效的 PNG')
            self._image(parent, content, img.get('alt', '').strip())

    def publish(self, folder_token, title, report_html):
        """Consume the original seven-column HTML before clipboard conversion."""
        if self.document_id or not folder_token or not title.strip():
            raise ValueError('需要指定新文档的文件夹和标题')
        soup = BeautifulSoup(report_html, 'html.parser')
        if not soup.find('table') or soup.select('table table, td[rowspan], td[colspan]'):
            raise ValueError('需要未展开的原始报告表格')
        for img in soup.find_all('img'):
            if not re.fullmatch(r'data:image/png;base64,[a-zA-Z0-9+/=]+', img.get('src', '')):
                raise ValueError('报告包含非内嵌图表')
        data = self._send('POST', 'docx/v1/documents', json={'folder_token': folder_token, 'title': title})
        self.document_id = data['document']['document_id']
        for node in soup.find_all(['h1', 'h2', 'h3', 'p', 'li', 'table']):
            if node.find_parent(['table', 'li']):
                continue
            if node.name != 'table':
                elements = _elements(node)
                if elements:
                    self._append(self.document_id, _text(elements))
                continue
            rows = [r.find_all(['td', 'th'], recursive=False) for r in node.find_all('tr')]
            if not rows:
                continue
            width = len(rows[0])
            if not 1 <= width <= 9 or any(len(r) != width for r in rows):
                raise PublishError('表格列数不一致，请检查草稿 ' + self.document_id)
            for offset in range(1, max(2, len(rows)), 8):
                chunk = rows[:1] + rows[offset:offset+8]
                table = self._append(self.document_id, {'block_type': 31, 'table': {'property': {
                    'row_size': len(chunk), 'column_size': width, 'header_row': True}}})
                cells = table['table'].get('cells') or table.get('children') or []
                if len(cells) != len(chunk)*width:
                    raise PublishError('飞书未返回完整单元格，请检查草稿 ' + self.document_id)
                for i, row in enumerate(chunk):
                    for j, cell in enumerate(row):
                        self._cell(cells[i*width+j], cell)
        return self.document_id
