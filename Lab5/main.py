from datetime import datetime, date
from typing import Annotated, Literal
from fastapi import FastAPI, Query, Path, Security, HTTPException, Request
from fastapi.security import HTTPBearer
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
import json

app = FastAPI(title='Personal Investment Dashboard API', version='1.0.0', servers=[{'url':'http://localhost:8000'}])
bearer = HTTPBearer(auto_error=False)
class Model(BaseModel):
    model_config = ConfigDict(extra='forbid')
class ErrorDetail(Model):
    code: str
    message: str
class Error(Model):
    error: ErrorDetail
class Stock(Model):
    stockId: str
    symbol: str
    exchange: str
    name: str
    sector: str | None
    currency: str
    active: bool
class Price(Model):
    stockId: str
    price: str = Field(pattern=r'^\d+(\.\d+)?$')
    currency: str
    providerTime: datetime
    freshness: Literal['current','delayed']
class TrendingStock(Stock):
    changePercent: str
class StockPage(Model):
    items: list[Stock]
    nextCursor: str | None
class TrendingPage(Model):
    items: list[TrendingStock]
    nextCursor: str | None
class Overview(Model):
    activeStockCount: int
    sourceAsOf: datetime
class DailyPoint(Model):
    day: date
    close: str
    providerTime: datetime
class HistoryPage(Model):
    stockId: str
    currency: str
    sourceAsOf: datetime
    items: list[DailyPoint]
    nextCursor: str | None
class WatchItem(Model):
    stockId: str
    addedAt: datetime
class WatchPage(Model):
    items: list[WatchItem]
    nextCursor: str | None
class AddItem(Model):
    stockId: str = Field(pattern=r'^[A-Z0-9.-]{1,20}:[A-Z0-9.-]{1,20}$', examples=['NASDAQ:AAPL'])
S={'stockId':'NASDAQ:AAPL','symbol':'AAPL','exchange':'NASDAQ','name':'Apple Inc.','sector':'Technology','currency':'USD','active':True}
P={'stockId':'NASDAQ:AAPL','price':'189.35','currency':'USD','providerTime':'2026-11-30T15:00:00Z','freshness':'current'}
W={'stockId':'NASDAQ:AAPL','addedAt':'2026-11-30T15:05:00Z'}
E={'items':[],'nextCursor':None}
def responses(example, status=200, missing=False, conflict=False):
    result={status:{'description':'Success','content':{'application/json':{'examples':{'sample':{'value':example}, **({'empty':{'value':{**example,'items':[],'nextCursor':None}}} if 'items' in example else {})}}}}}
    for n,c,m in [(400,'invalid_request','Invalid input'),(401,'authentication_required','Sign in'),(429,'rate_limited','Try again later'),(503,'service_unavailable','Temporarily unavailable')]+ ([(404,'not_found','Resource not visible')] if missing else [])+ ([(409,'already_exists','Stock already in Watchlist')] if conflict else []):
        result[n]={'model':Error,'description':m,'content':{'application/json':{'example':{'error':{'code':c,'message':m}}}}}
        if n==429: result[n]['headers']={'Retry-After':{'schema':{'type':'integer'},'description':'Seconds to wait'}}
    return result
@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=400,content={'error':{'code':'invalid_request','message':'Invalid input'}})
@app.exception_handler(HTTPException)
async def error(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code,content={'error':exc.detail},headers=exc.headers)
def stub():
    raise HTTPException(503,detail={'code':'service_unavailable','message':'Contract prototype: storage and authentication not implemented'})
# Contract-only routes. Production must verify token and ownership before accessing data.
Auth=Annotated[object,Security(bearer)]
Limit=Annotated[int,Query(ge=1,le=100)]
Cursor=Annotated[str|None,Query(min_length=1,max_length=512)]
Id=Annotated[str,Path(pattern=r'^[A-Z0-9.-]{1,20}:[A-Z0-9.-]{1,20}$')]
@app.get('/v1/market/overview',response_model=Overview,responses=responses({'activeStockCount':6100,'sourceAsOf':'2026-11-30T15:00:00Z'}))
def overview(auth:Auth): stub()
@app.get('/v1/stocks/trending',response_model=TrendingPage,responses=responses({'items':[{**S,'changePercent':'2.15'}],'nextCursor':None}))
def trending(auth:Auth,limit:Limit=20,cursor:Cursor=None): stub()
@app.get('/v1/stocks',response_model=StockPage,responses=responses({'items':[S],'nextCursor':None}))
def stocks(auth:Auth,q:Annotated[str|None,Query(min_length=1,max_length=100)]=None,sector:Annotated[str|None,Query(min_length=1,max_length=80)]=None,exchange:Annotated[str|None,Query(pattern=r'^[A-Z0-9.-]{1,20}$')]=None,active:bool=True,limit:Limit=20,cursor:Cursor=None): stub()
@app.get('/v1/stocks/{stockId}',response_model=Stock,responses=responses(S,missing=True))
def stock(stockId:Id,auth:Auth): stub()
@app.get('/v1/stocks/{stockId}/price',response_model=Price,responses=responses(P,missing=True))
def price(stockId:Id,auth:Auth): stub()
H={'stockId':'NASDAQ:AAPL','currency':'USD','sourceAsOf':'2026-11-30T21:00:00Z','items':[{'day':'2026-11-30','close':'189.35','providerTime':'2026-11-30T21:00:00Z'}],'nextCursor':None}
@app.get('/v1/stocks/{stockId}/history',response_model=HistoryPage,responses=responses(H,missing=True),description='Daily raw close; inclusive start and end, maximum 366 calendar days; validate range on server.')
def history(stockId:Id,auth:Auth,start:date,end:date,limit:Limit=20,cursor:Cursor=None): stub()
@app.get('/v1/watchlist',response_model=WatchPage,responses=responses({'items':[W],'nextCursor':None}))
def watchlist(auth:Auth,limit:Limit=20,cursor:Cursor=None): stub()
@app.post('/v1/watchlist/items',status_code=201,response_model=WatchItem,responses=responses(W,201,missing=True,conflict=True))
def add_item(body:AddItem,auth:Auth): stub()
@app.delete('/v1/watchlist/items/{stockId}',status_code=204,responses={k:v for k,v in responses({},missing=True).items() if k!=200})
def remove_item(stockId:Id,auth:Auth): stub()
# FastAPI normally documents 422. This contract maps validation to 400.
original=app.openapi
def openapi():
    schema=original()
    for path in schema['paths'].values():
        for operation in path.values(): operation.get('responses',{}).pop('422',None)
    return schema
app.openapi=openapi
if __name__=='__main__':
    with open('openapi.json','w',encoding='utf-8') as f: json.dump(app.openapi(),f,ensure_ascii=False,indent=2)
