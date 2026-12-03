"""Online album metadata lookup; shared by Organizer and album actions."""
from . import mora
from .apple import AppleMetadata


class OnlineMetadata:
    def __init__(self):
        self.apple = AppleMetadata()

    def provider(self, params):
        provider = params.get('provider')
        if provider not in ('mora', 'apple'):
            raise ValueError('请选择元数据来源')
        return provider

    def search(self, params):
        provider = self.provider(params)
        keyword = params.get('keyword')
        if not isinstance(keyword, str) or not keyword.strip() or len(keyword) > 512:
            raise ValueError('请输入搜索关键词')
        try:
            return (mora.search if provider == 'mora' else self.apple.search)(keyword.strip())
        except OSError as exc:
            raise ValueError(f'在线搜索失败：{exc}') from None

    def candidate(self, params, local):
        provider = self.provider(params)
        try:
            if provider == 'mora':
                return mora.candidate(params.get('url'), local['catalogs'], local['trackIds'])
            return self.apple.candidate(params.get('url'))
        except (OSError, KeyError, TypeError, AttributeError, IndexError) as exc:
            raise ValueError(f'在线元数据请求失败：{exc}') from None
