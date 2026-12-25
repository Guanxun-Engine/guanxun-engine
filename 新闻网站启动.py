import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'新闻网站'))
from web_app import app, start_home_page_warmup
if __name__=='__main__':
    start_home_page_warmup()  # 后台先把首页要用的模板和记录准备好，第一次打开不用多等
    app.run(host='127.0.0.1',port=8003,debug=False,use_reloader=False,threaded=True)
