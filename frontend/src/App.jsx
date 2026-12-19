import { Route, Routes } from 'react-router-dom';
import Layout from './components/Layout';
import Overview from './pages/Overview';
import RatiosDupont from './pages/RatiosDupont';
import Analysis from './pages/Analysis';
import Benchmark from './pages/Benchmark';
import Risk from './pages/Risk';
import Quality from './pages/Quality';
import Scenario from './pages/Scenario';
import Summary from './pages/Summary';
import Chat from './pages/Chat';
import DataEntry from './pages/DataEntry';

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Overview />} />
        <Route path="chi-so" element={<RatiosDupont />} />
        <Route path="phan-tich" element={<Analysis />} />
        <Route path="doi-sanh" element={<Benchmark />} />
        <Route path="rui-ro" element={<Risk />} />
        <Route path="chat-luong" element={<Quality />} />
        <Route path="kich-ban" element={<Scenario />} />
        <Route path="tom-tat" element={<Summary />} />
        <Route path="hoi-dap" element={<Chat />} />
        <Route path="nhap-lieu" element={<DataEntry />} />
        <Route path="*" element={<Overview />} />
      </Route>
    </Routes>
  );
}
