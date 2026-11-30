import {test} from 'node:test';
import assert from 'node:assert/strict';
import {scaled} from '../src/api.js';
test('payment input preserves exact paise',()=>{assert.equal(scaled('1.01'),101);assert.equal(scaled('0.29'),29);assert.equal(scaled('100'),10000);});
test('stock supports grams and zero counted stock',()=>{assert.equal(scaled('0.125',3),125);assert.equal(scaled('0',3),0);});
test('rejects precision loss, negative and non-finite inputs',()=>{for(const value of ['1.001','-1','Infinity','1e5','','NaN']) assert.throws(()=>scaled(value));});
