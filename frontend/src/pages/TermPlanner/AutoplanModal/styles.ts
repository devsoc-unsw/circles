import { Typography } from 'antd';
import styled from 'styled-components';

const NotificationSpan = styled.span`
  color: ${({ theme }) => theme.text};
`;

const Title = styled.span`
  display: flex;
  align-items: center;
  gap: 10px;
`;

const TitleIcon = styled.span`
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 8px;
  font-size: 16px;
  color: #fff;
  background-color: ${({ theme }) => theme.purplePrimary};
`;

const Body = styled.div`
  display: flex;
  flex-direction: column;
  gap: 20px;
  padding: 4px 0 8px;
`;

const Section = styled.section`
  display: flex;
  flex-direction: column;
  gap: 8px;
`;

const SectionHeader = styled.div`
  display: flex;
  align-items: center;
  justify-content: space-between;
`;

const SectionTitle = styled(Typography.Text)`
  font-weight: 600;
`;

const UocBadge = styled.span`
  padding: 1px 10px;
  border-radius: 10px;
  font-size: 12px;
  font-weight: 600;
  color: #fff;
  background-color: ${({ theme }) => theme.uocBadge.backgroundColor};
`;

const CourseList = styled.div`
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  max-height: 128px;
  overflow-y: auto;
  padding: 10px;
  border-radius: 8px;
  border: 1px solid ${({ theme }) => theme.termBoxWrapper.borderColor};
  background-color: ${({ theme }) => theme.degreeCard.backgroundColor};
`;

const CourseChip = styled.span`
  padding: 2px 10px;
  border-radius: 6px;
  font-size: 13px;
  font-weight: 500;
  color: ${({ theme }) => theme.text};
  background-color: ${({ theme }) => theme.draggableCourse.backgroundColor};
`;

const Hint = styled(Typography.Text)`
  font-size: 13px;
`;

export default {
  NotificationSpan,
  Title,
  TitleIcon,
  Body,
  Section,
  SectionHeader,
  SectionTitle,
  UocBadge,
  CourseList,
  CourseChip,
  Hint
};
