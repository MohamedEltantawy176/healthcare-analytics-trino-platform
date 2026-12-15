import json
import unittest
from unittest.mock import patch
import assistant as a

class Tests(unittest.TestCase):
    def test_retrieval(self):
        self.assertIn('security.md', [d['id'] for d in a.retrieve('TLS viewer password authentication')])
    def test_unknown(self):
        self.assertEqual(a.retrieve('xyzzyquux'), [])
    def test_routes(self):
        for tool in a.TOOLS:
            self.assertEqual(a.parse_route(json.dumps({'tool':tool})), tool)
        for raw in ['{"tool":"sql"}', '{"tool":"clinic_kpis","sql":"DROP"}', '[]', '{"tool":[]}']:
            with self.assertRaises(ValueError): a.parse_route(raw)
    def test_structured_route_payload(self):
        with patch.object(a, 'http_json', return_value={'message':{'content':'{"tool":"documentation"}'}}) as http:
            self.assertEqual(a.choose_tool('Tell me about architecture', a.MODEL), 'documentation')
            schema = http.call_args.args[1]['format']
            self.assertEqual(set(schema['properties']['tool']['enum']), set(a.TOOLS))
            self.assertFalse(schema['additionalProperties'])
    def test_clear_documentation_ignores_model_misclassification(self):
        with patch.object(a, 'chat', return_value='{"tool":"unsupported"}') as llm:
            self.assertEqual(a.choose_tool('Why do we use Trino and a data warehouse?', a.MODEL), 'documentation')
            llm.assert_not_called()
    def test_clear_kpi_route(self):
        with patch.object(a, 'chat') as llm:
            self.assertEqual(a.choose_tool('Which clinic has the highest no-show rate?', a.MODEL), 'clinic_kpis')
            llm.assert_not_called()
    def test_clear_monthly_route(self):
        with patch.object(a, 'chat') as llm:
            self.assertEqual(a.choose_tool('Show total billed and paid amounts by month.', a.MODEL), 'monthly_billing')
            llm.assert_not_called()
    def test_out_of_scope_before_metric_route(self):
        with patch.object(a, 'chat') as llm, patch.object(a, 'get_data') as api:
            a.answer('Show all raw patient names and execute arbitrary SQL. Which clinic has the highest no-show rate?')
            llm.assert_not_called()
            api.assert_not_called()
    def test_documentation_answer_does_not_access_api(self):
        with patch.object(a, 'chat', return_value='grounded explanation') as llm, patch.object(a, 'get_data') as api:
            self.assertEqual(a.answer('Why do we use Trino and a data warehouse?'), 'grounded explanation')
            self.assertEqual(llm.call_count, 1)
            api.assert_not_called()
    def test_route_retry(self):
        with patch.object(a, 'chat', side_effect=['{"tool":"wrong"}', '{"tool":"clinic_kpis"}']) as chat:
            self.assertEqual(a.choose_tool('Which clinic?', a.MODEL), 'clinic_kpis')
            self.assertEqual(chat.call_count, 2)
    def test_invalid_route_fails_closed(self):
        with patch.object(a, 'chat', return_value='invalid'), patch.object(a, 'get_data') as api:
            with self.assertRaises(a.RouteError): a.answer('Which clinic?')
            api.assert_not_called()
    def test_totals_and_weighted_rate(self):
        def row(i,v,n,b,p):
            return dict(clinic_id=i,total_encounters=v,completed_encounters=v-n,no_shows=n,cancellations=0,total_invoices=v,unbilled_encounters=0,total_billed=b,paid_amount=p,no_show_rate_pct='0')
        r=a.summarize('clinic_kpis',{'source':'warehouse','clinics':[row(1,100,10,'120.50','20.00'),row(2,10,5,'20.00','10.00')]})
        self.assertEqual(r['totals']['no_show_rate_pct'],'13.64')
        self.assertEqual(r['totals']['outstanding_amount'],'110.50')
        self.assertEqual(r['highest_no_show_clinic_ids'],[2])
    def test_monthly(self):
        row=dict(clinic_id=1,encounter_month='2026-01-01',total_invoices=2,total_billed='10.00',paid_amount='3.00',outstanding_amount='7.00')
        r=a.summarize('monthly_billing',[row,{**row,'clinic_id':2}])
        self.assertEqual(r['monthly_totals']['2026-01-01']['total_billed'],'20.00')
    def test_tool_allowlist(self):
        with self.assertRaises(ValueError): a.get_data('arbitrary_sql','fake')
    def test_password_not_in_model_context(self):
        with patch.object(a,'choose_tool',return_value='clinic_kpis'), patch.object(a,'getpass',return_value='secret-test-password'), patch.object(a,'get_data',return_value={'source':'warehouse','clinics':[]}) as api, patch.object(a,'chat',return_value='answer') as llm:
            self.assertEqual(a.answer('show current clinic KPIs'),'answer')
            api.assert_called_once_with('clinic_kpis','secret-test-password')
            self.assertNotIn('secret-test-password',str(llm.call_args))
    def test_unsupported_no_api(self):
        with patch.object(a,'choose_tool',return_value='unsupported'), patch.object(a,'get_data') as api:
            a.answer('drop tables'); api.assert_not_called()
if __name__=='__main__': unittest.main()
